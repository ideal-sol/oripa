<?php

namespace App\Domain\Identity\Services;

use App\Support\V2DatabaseTimestamp;
use App\Domain\Identity\Contracts\V2ExternalIdentityProvider;
use App\Domain\Identity\Contracts\V2SecurityEventSink;
use App\Domain\Identity\Enums\V2Realm;
use App\Domain\Identity\Enums\V2UserState;
use App\Domain\Identity\Exceptions\V2AuthenticationException;
use App\Domain\Identity\Exceptions\V2OidcProtocolException;
use App\Domain\Line\Services\V2LineFriendService;
use App\Domain\Outbox\Services\V2OutboxService;
use App\Models\V2\ExternalIdentityAccount;
use App\Models\V2\ExternalIdentityAccountHistory;
use App\Models\V2\ExternalIdentityTransaction;
use App\Models\V2\User;
use App\Models\V2\UserSession;
use Carbon\CarbonImmutable;
use Illuminate\Database\QueryException;
use Illuminate\Http\Request;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use RuntimeException;
use SensitiveParameter;
use Throwable;

final class V2ExternalIdentityService
{
    public function __construct(
        private readonly V2ExternalIdentityProviderRegistry $providers,
        private readonly V2IdentityCorrelation $correlation,
        private readonly V2SecureToken $tokens,
        private readonly V2PasswordPolicy $passwords,
        private readonly V2SessionManager $sessions,
        private readonly V2RateLimiter $rateLimiter,
        private readonly V2OutboxService $outbox,
        private readonly V2SecurityEventSink $events,
        private readonly V2LineFriendService $lineFriends,
        private readonly V2AgencyAttributionService $attributions
    ) {
    }

    /**
     * @return array{authorization_url: string, binding_token: string, expires_at: \DateTimeInterface}
     */
    public function start(
        string $purpose,
        string $returnPath,
        string $ip,
        string $requestId,
        ?User $user,
        Request $request
    ): array {
        return $this->startForProvider(
            'google',
            $purpose,
            $returnPath,
            $ip,
            $requestId,
            $user,
            $request
        );
    }

    /**
     * @return array{authorization_url: string, binding_token: string, expires_at: \DateTimeInterface}
     */
    public function startForProvider(
        string $providerCode,
        string $purpose,
        string $returnPath,
        string $ip,
        string $requestId,
        ?User $user,
        Request $request,
        mixed $advertisingCode = null
    ): array {
        if (! in_array($purpose, ['login', 'link', 'reauthentication'], true)) {
            throw $this->invalidRequest();
        }
        if ($purpose !== 'login' && $user === null) {
            throw new V2AuthenticationException('AUTHENTICATION_REQUIRED', 401);
        }
        $provider = $this->provider($providerCode);
        if ($returnPath === '/mypage/line' && ($providerCode !== 'line' || $purpose === 'login')) {
            throw new V2AuthenticationException('INVALID_REDIRECT', 422, 'The return path is not allowed.');
        }
        $this->assertReturnPath($returnPath);
        try {
            if ($purpose === 'login') {
                $this->rateLimiter->assertGlobal('oidc_login_start', $ip);
            } else {
                $this->rateLimiter->assertSubject(
                    'oidc_link_start',
                    $user->public_id.'|'.$purpose
                );
            }
        } catch (V2AuthenticationException $exception) {
            $this->events->record('external_identity_rate_limited', [
                'realm' => $user === null ? 'system' : 'user',
                'subject_id' => $user?->public_id,
                'reason' => strtolower($exception->errorCode),
            ]);
            throw $exception;
        }

        $sessionHash = null;
        if ($purpose !== 'login') {
            try {
                $session = $this->sessions->requireActiveUserSession(
                    $request,
                    (int) $user?->getKey()
                );
            } catch (RuntimeException) {
                throw new V2AuthenticationException('AUTHENTICATION_REQUIRED', 401);
            }
            $sessionHash = (string) $session->getKey();
        }

        $lineConfiguration = app(\App\Domain\Line\Services\V2LineConfiguration::class);
        $lineRevision = $provider->code() === 'line' ? $lineConfiguration->loginRevision() : null;
        $lineBot = $provider->code() === 'line' ? $lineConfiguration->currentBot() : null;
        $state = $this->tokens->generate();
        $nonce = $this->tokens->generate();
        $verifier = $this->pkceVerifier();
        $binding = $this->tokens->generate();
        try {
            $redirectUri = $provider->redirectUri();
            $authorizationUrl = $provider->authorizationUrl(
                $state,
                $nonce,
                $this->base64Url(hash('sha256', $verifier, true))
            );
        } catch (V2OidcProtocolException) {
            throw new V2AuthenticationException(
                'EXTERNAL_IDENTITY_UNAVAILABLE',
                503,
                'External identity authentication is unavailable.',
                true,
                30
            );
        }
        $expiresAt = now()->startOfSecond()->addMinutes(
            (int) config('v2_identity.external_identity.transaction_ttl_minutes', 10)
        );
        ExternalIdentityTransaction::query()->create([
            'provider' => $provider->code(),
            'line_login_revision' => $lineRevision,
            'line_bot_id' => $lineBot?->id,
            'line_bot_revision' => $lineBot?->authentication_revision,
            'purpose' => $purpose,
            'state_hash' => $this->tokens->hash($state),
            'nonce_hash' => $this->tokens->hash($nonce),
            'code_verifier_ciphertext' => Crypt::encryptString($verifier),
            'advertising_code_candidate' => $purpose === 'login'
                ? $this->attributions->candidate($advertisingCode) : null,
            'browser_binding_hash' => $this->tokens->hash($binding),
            'user_id' => $user?->getKey(),
            'user_session_hash' => $sessionHash,
            'return_path' => $returnPath,
            'redirect_uri' => $redirectUri,
            'request_id' => $this->requestId($requestId),
            'status' => 'pending',
            'expires_at' => $expiresAt,
        ]);
        $this->events->record('oidc_start', [
            'realm' => $user === null ? 'system' : 'user',
            'subject_id' => $user?->public_id,
            'method' => $provider->code(),
            'stage' => $purpose,
        ]);

        return [
            'authorization_url' => $authorizationUrl,
            'binding_token' => $binding,
            'expires_at' => $expiresAt,
        ];
    }

    /**
     * @return array{
     *   purpose: string,
     *   return_path: string,
     *   user: User,
     *   session: array{token: string, absolute_expires_at: \DateTimeInterface}
     * }
     */
    public function callback(
        #[SensitiveParameter] string $state,
        #[SensitiveParameter] string $authorizationCode,
        #[SensitiveParameter] string $bindingToken,
        string $callbackUrl,
        string $ip,
        Request $request
    ): array {
        return $this->callbackForProvider(
            'google',
            $state,
            $authorizationCode,
            $bindingToken,
            $callbackUrl,
            $ip,
            $request
        );
    }

    /**
     * @return array{
     *   purpose: string,
     *   return_path: string,
     *   user: User,
     *   session: array{token: string, absolute_expires_at: \DateTimeInterface}
     * }
     */
    public function callbackForProvider(
        string $providerCode,
        #[SensitiveParameter] string $state,
        #[SensitiveParameter] string $authorizationCode,
        #[SensitiveParameter] string $bindingToken,
        string $callbackUrl,
        string $ip,
        Request $request
    ): array {
        $provider = $this->provider($providerCode);
        $stateHash = $this->tokens->hash($state);
        $claimedTransactionId = null;
        try {
            $this->rateLimiter->assertAccount('oidc_callback_failure', $stateHash, $ip);
            $claimed = $this->claimTransaction(
                $provider->code(),
                $stateHash,
                $bindingToken,
                $callbackUrl,
                $request
            );
            $claimedTransactionId = $claimed['transaction']->getKey();
            if ($providerCode === 'line') {
                $configuration = app(\App\Domain\Line\Services\V2LineConfiguration::class);
                $bot = $configuration->currentBot();
                $transaction = $claimed['transaction'];
                if ($transaction->line_bot_id === null || (int) ($transaction->line_login_revision ?? 1) !== $configuration->loginRevision()
                    || ($transaction->line_bot_id !== null && ((int) $transaction->line_bot_id !== (int) $bot?->id || (int) $transaction->line_bot_revision !== (int) $bot?->authentication_revision))) {
                    throw new V2OidcProtocolException('provider_configuration_changed');
                }
            }
            $identity = $provider->verifyAuthorizationCode(
                $authorizationCode,
                $claimed['verifier'],
                $claimed['transaction']->nonce_hash
            );

            $result = $this->complete(
                $claimedTransactionId,
                $provider,
                $identity,
                $request
            );
            if ($provider instanceof V2LineExternalIdentityProvider && (bool) config('v2_line.friendship_check_enabled', false)) {
                try {
                    $flag = $provider->friendshipStatus();
                    $observedAt = CarbonImmutable::now();
                } catch (Throwable) {
                    try {
                        $this->events->record('line_friendship_check_failed', ['realm' => 'user', 'subject_id' => $result['user']->public_id, 'reason' => 'friendship_check_failed']);
                    } catch (Throwable) {
                        \Illuminate\Support\Facades\Log::warning('line_check_audit_unavailable', ['reason_code' => 'friendship_check_failed']);
                    }
                    $result['line_result'] = 'friendship_check_failed';
                    return $result;
                }
                $result['line_result'] = $this->lineFriends->applyObservation($identity->subject, $result['user'], $flag, $observedAt, $claimed['transaction']->request_id, $claimed['transaction']->line_bot_id, $claimed['transaction']->line_login_revision, $claimed['transaction']->line_bot_revision);
            }
            return $result;
        } catch (V2OidcProtocolException $exception) {
            if ($claimedTransactionId === null) {
                $this->expirePendingTransaction($stateHash);
            }
            $this->failTransaction($claimedTransactionId);
            $this->rateLimiter->hitAccount('oidc_callback_failure', $stateHash, $ip);
            $this->events->record($this->protocolEvent($exception->reasonCode), [
                'realm' => 'system',
                'method' => $provider->code(),
                'reason' => $exception->reasonCode,
            ]);
            throw $this->invalidExternalIdentity();
        } catch (V2AuthenticationException $exception) {
            $this->failTransaction($claimedTransactionId);
            if ($exception->status !== 429) {
                $this->rateLimiter->hitAccount('oidc_callback_failure', $stateHash, $ip);
            }
            throw $exception;
        } catch (QueryException) {
            $this->failTransaction($claimedTransactionId);
            throw new V2AuthenticationException(
                'EXTERNAL_IDENTITY_CONFLICT',
                409,
                'The external identity request conflicts with an existing account.'
            );
        } catch (Throwable) {
            $this->failTransaction($claimedTransactionId);
            $this->events->record('oidc_provider_failure', [
                'realm' => 'system',
                'method' => $provider->code(),
                'reason' => 'processing_failed',
            ]);
            throw $this->invalidExternalIdentity();
        } finally {
            if ($provider instanceof V2LineExternalIdentityProvider) $provider->discardAccessToken();
        }
    }

    /**
     * @return Collection<int, array{id: string, provider: string, linked_at: string, last_authenticated_at: ?string}>
     */
    public function identities(User $user): Collection
    {
        return ExternalIdentityAccount::query()
            ->where('user_id', $user->getKey())
            ->whereNull('revoked_at')
            ->orderBy('id')
            ->get()
            ->map(fn (ExternalIdentityAccount $account): array => [
                'id' => $account->public_id,
                'provider' => $account->provider,
                'linked_at' => $account->linked_at->toIso8601String(),
                'last_authenticated_at' => $account->last_authenticated_at?->toIso8601String(),
            ]);
    }

    /** Selects a failure representation only. The callback still validates and claims its own transaction. */
    public function lineGuidanceStateHash(Request $request): ?string
    {
        $state = $request->query('state');
        if (! $request->isMethod('GET') || ! is_string($state) || $state !== $request->input('state')
            || ! preg_match('/\A[0-9a-f]{64}\z/', $state)) {
            return null;
        }
        $hash = $this->tokens->hash($state);
        $eligible = ExternalIdentityTransaction::query()->where('state_hash', $hash)
            ->where('provider', 'line')->whereIn('purpose', ['link', 'reauthentication'])
            ->where('return_path', '/mypage/line')->exists();

        return $eligible ? $hash : null;
    }

    public function recordLineGuidanceBindingFailure(string $stateHash, string $ip, bool $cookiePresent): void
    {
        try {
            if ($this->rateLimiter->takeAccountAttempt('oidc_callback_guidance', $stateHash, $ip)) {
                $this->events->record('oidc_state_rejected', [
                    'realm' => 'system',
                    'method' => 'line',
                    'reason' => $cookiePresent ? 'browser_binding_malformed' : 'browser_binding_missing',
                ]);
            }
        } catch (Throwable) {
            // Best-effort failure telemetry must not change the failed authentication response.
        }
    }

    public function lineBrowserReturnSession(Request $request): ?string
    {
        $state = $request->query('state');
        $cookieName = (string) config('v2_identity.external_identity.transaction_cookie', '__Host-oripa_oidc_transaction');
        $binding = $request->cookies->all()[$cookieName] ?? null;
        if (! is_string($state) || ! preg_match('/\A[0-9a-f]{64}\z/', $state) || ! is_string($binding)) return null;
        $transaction = ExternalIdentityTransaction::query()->where('state_hash', $this->tokens->hash($state))
            ->where('provider', 'line')->whereIn('purpose', ['link', 'reauthentication'])
            ->where('return_path', '/mypage/line')->where('status', 'pending')
            ->where('expires_at', '>', V2DatabaseTimestamp::format(now()))->first();
        if ($transaction === null || ! hash_equals($transaction->browser_binding_hash, $this->tokens->hash($binding))) return null;
        try {
            $session = $this->sessions->requireActiveUserSession($request, (int) $transaction->user_id);
            return hash_equals($transaction->user_session_hash, (string) $session->getKey()) ? (string) $session->getKey() : null;
        } catch (Throwable) {
            return null;
        }
    }

    public function cancelLineBrowserReturn(Request $request): void
    {
        if ($this->lineBrowserReturnSession($request) === null) return;
        DB::transaction(function () use ($request): void {
            $transaction = ExternalIdentityTransaction::query()->where('provider', 'line')
                ->where('state_hash', $this->tokens->hash($request->query('state')))
                ->where('status', 'pending')->lockForUpdate()->first();
            $transaction?->forceFill(['status' => 'revoked', 'revoked_at' => now()->startOfSecond(), 'used_at' => now()->startOfSecond()])->save();
        }, 3);
    }

    /**
     * @return array{token: string, absolute_expires_at: \DateTimeInterface}
     */
    public function reauthenticatePassword(
        User $user,
        Request $request,
        #[SensitiveParameter] string $password
    ): array {
        $sessionHash = $this->sessions->sessionIdHash($request, V2Realm::User);
        if ($sessionHash === null) {
            throw new V2AuthenticationException('AUTHENTICATION_REQUIRED', 401);
        }
        try {
            $this->rateLimiter->assertSubject(
                'user_password_reauthentication',
                $sessionHash
            );
        } catch (V2AuthenticationException $exception) {
            $this->events->record('external_identity_rate_limited', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'reason' => strtolower($exception->errorCode),
            ]);
            throw $exception;
        }
        if (
            ! $user->password_login_enabled
            || ! $this->passwords->verify($password, $user->password_hash)
        ) {
            $this->events->record('user_reauthentication_failed', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => 'password',
                'reason' => 'invalid_credential',
            ]);
            throw new V2AuthenticationException(
                'INVALID_REAUTHENTICATION',
                401,
                'The reauthentication request could not be completed.'
            );
        }

        return DB::transaction(function () use ($user, $request): array {
            $session = $this->sessions->requireActiveUserSession(
                $request,
                (int) $user->getKey(),
                true
            );
            $rotated = $this->sessions->rotateLockedUserSession($session);
            $this->events->record('user_reauthentication_succeeded', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => 'password',
            ]);

            return $rotated;
        }, 3);
    }

    /**
     * @return array{token: string, absolute_expires_at: \DateTimeInterface}
     */
    public function unlinkGoogle(User $user, Request $request): array
    {
        return $this->unlink('google', $user, $request);
    }

    /**
     * @return array{token: string, absolute_expires_at: \DateTimeInterface}
     */
    public function unlink(string $providerCode, User $user, Request $request): array
    {
        $provider = $this->provider($providerCode);
        try {
            $this->rateLimiter->assertSubject('oidc_unlink', $user->public_id);
        } catch (V2AuthenticationException $exception) {
            $this->events->record('external_identity_rate_limited', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'reason' => strtolower($exception->errorCode),
            ]);
            throw $exception;
        }

        try {
            return DB::transaction(function () use ($provider, $user, $request): array {
                $session = $this->sessions->requireFreshUserSession(
                    $request,
                    (int) $user->getKey(),
                    true,
                    (int) config('v2_identity.external_identity.recent_auth_minutes', 5)
                );
                $lockedUser = User::query()->whereKey($user->getKey())->lockForUpdate()->firstOrFail();
                $account = ExternalIdentityAccount::query()
                    ->where('user_id', $lockedUser->getKey())
                    ->where('provider', $provider->code())
                    ->whereNull('revoked_at')
                    ->lockForUpdate()
                    ->first();
                $hasOtherCredential = ExternalIdentityAccount::query()
                    ->where('user_id', $lockedUser->getKey())
                    ->where('provider', '!=', $provider->code())
                    ->whereNull('revoked_at')
                    ->exists();
                if (
                    $account === null
                    || (! $lockedUser->password_login_enabled && ! $hasOtherCredential)
                ) {
                    throw new V2AuthenticationException(
                        'LAST_CREDENTIAL_REQUIRED',
                        409,
                        'The last available sign-in credential cannot be removed.'
                    );
                }

                $now = now()->startOfSecond();
                $account->forceFill(['revoked_at' => $now])->save();
                $this->history($account, 'unlinked', $this->requestId($request->header('X-Request-ID')));
                DB::table('user_remember_devices')
                    ->where('user_id', $lockedUser->getKey())
                    ->whereNull('revoked_at')
                    ->update(['revoked_at' => app(V2SessionPolicy::class)->canonicalTime($now)]);
                UserSession::query()
                    ->where('user_id', $lockedUser->getKey())
                    ->whereKeyNot($session->getKey())
                    ->whereNull('revoked_at')
                    ->update(['revoked_at' => app(V2SessionPolicy::class)->canonicalTime($now)]);
                $rotated = $this->sessions->rotateLockedUserSession($session);
                $this->outbox->enqueue(
                    'identity.external-identity-unlinked',
                    'user',
                    $lockedUser->public_id,
                    'identity.external_identity.unlinked',
                    ['provider' => $provider->code()],
                    'external-unlinked:'.$account->public_id
                );
                $this->events->record('external_unlink_succeeded', [
                    'realm' => 'user',
                    'subject_id' => $lockedUser->public_id,
                    'method' => $provider->code(),
                ]);

                return $rotated;
            }, 3);
        } catch (V2AuthenticationException $exception) {
            $this->events->record('external_unlink_rejected', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => $provider->code(),
                'reason' => strtolower($exception->errorCode),
            ]);
            throw $exception;
        } catch (RuntimeException) {
            $this->events->record('external_unlink_rejected', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => $provider->code(),
                'reason' => 'fresh_authentication_required',
            ]);
            throw new V2AuthenticationException(
                'FRESH_AUTHENTICATION_REQUIRED',
                403,
                'Recent authentication is required.'
            );
        }
    }

    /**
     * @return array{transaction: ExternalIdentityTransaction, verifier: string}
     */
    private function claimTransaction(
        string $provider,
        string $stateHash,
        #[SensitiveParameter] string $bindingToken,
        string $callbackUrl,
        Request $request
    ): array {
        return DB::transaction(function () use (
            $provider,
            $stateHash,
            $bindingToken,
            $callbackUrl,
            $request
        ): array {
            $transaction = ExternalIdentityTransaction::query()
                ->where('provider', $provider)
                ->where('state_hash', $stateHash)
                ->lockForUpdate()
                ->first();
            if (
                $transaction === null
                || $transaction->status !== 'pending'
                || ! $transaction->expires_at->isFuture()
                || ! hash_equals(
                    $transaction->browser_binding_hash,
                    $this->tokens->hash($bindingToken)
                )
                || ! hash_equals($transaction->redirect_uri, $callbackUrl)
            ) {
                throw new V2OidcProtocolException('state_or_transaction_rejected');
            }
            if ($transaction->purpose !== 'login') {
                $currentHash = $this->sessions->sessionIdHash($request, V2Realm::User);
                if (
                    $currentHash === null
                    || ! hash_equals($transaction->user_session_hash, $currentHash)
                ) {
                    throw new V2OidcProtocolException('session_binding_rejected');
                }
                $active = UserSession::query()
                    ->whereKey($currentHash)
                    ->where('user_id', $transaction->user_id)
                    ->whereNull('revoked_at')
                    ->where('idle_expires_at', '>', app(V2SessionPolicy::class)->currentTime())
                    ->where('absolute_expires_at', '>', app(V2SessionPolicy::class)->currentTime())
                    ->exists();
                if (! $active) {
                    throw new V2OidcProtocolException('session_binding_rejected');
                }
            }
            $transaction->forceFill([
                'status' => 'processing',
                'processing_at' => now()->startOfSecond(),
            ])->save();

            return [
                'transaction' => $transaction,
                'verifier' => Crypt::decryptString($transaction->code_verifier_ciphertext),
            ];
        }, 3);
    }

    /**
     * @return array{
     *   purpose: string,
     *   return_path: string,
     *   user: User,
     *   session: array{token: string, absolute_expires_at: \DateTimeInterface}
     * }
     */
    private function complete(
        int $transactionId,
        V2ExternalIdentityProvider $provider,
        V2VerifiedExternalIdentity $identity,
        Request $request
    ): array {
        return DB::transaction(function () use (
            $transactionId,
            $provider,
            $identity,
            $request
        ): array {
            if ($provider->code() === 'line') {
                if (! (bool) config('v2_line.friendship_check_enabled', false)) {
                    app(\App\Domain\Point\Services\V2FinancialAdmission::class)->enter();
                }
                app(\App\Domain\Line\Services\V2LineMessagingSettingService::class)->setting(true);
            }
            $transaction = ExternalIdentityTransaction::query()
                ->whereKey($transactionId)
                ->where('status', 'processing')
                ->lockForUpdate()
                ->firstOrFail();
            if ($provider->code() === 'line') {
                $configuration = app(\App\Domain\Line\Services\V2LineConfiguration::class);
                $bot = $configuration->currentBot();
                if ($transaction->line_bot_id === null || (int) ($transaction->line_login_revision ?? 1) !== $configuration->loginRevision()
                    || ($transaction->line_bot_id !== null && ((int) $transaction->line_bot_id !== (int) $bot?->id || (int) $transaction->line_bot_revision !== (int) $bot?->authentication_revision))) {
                    throw new V2OidcProtocolException('provider_configuration_changed');
                }
            }
            $hashInput = $provider->code().'|'.$identity->issuer.'|'.$identity->subject;
            $subjectHashes = $provider->code() === 'line' ? $this->correlation->hashes($hashInput) : [$this->correlation->hash($hashInput)];
            $subjectHash = $provider->code() === 'line'
                ? app(\App\Domain\Line\Services\V2LineSubjectVault::class)->canonicalHash($identity->subject)
                : $subjectHashes[0];
            $account = ExternalIdentityAccount::query()
                ->where('provider', $provider->code())
                ->where('issuer', $provider->issuer())
                ->whereIn('subject_hash', $subjectHashes)
                ->whereNull('superseded_at')
                ->lockForUpdate()
                ->first();

            $subjectHash = $account?->subject_hash ?? $subjectHash;

            // Capture before completeLink/completeLogin can change External Identity.
            $conversion = $provider->code() === 'line'
                ? app(\App\Domain\Line\Services\V2LineFriendConversionRecorder::class) : null;
            $conversionUserId = $transaction->purpose === 'login' ? $account?->user_id : $transaction->user_id;
            $conversionBefore = $conversion !== null && $conversionUserId !== null
                ? $conversion->before((int) $conversionUserId) : null;

            $result = match ($transaction->purpose) {
                'login' => $this->completeLogin(
                    $transaction,
                    $provider,
                    $identity,
                    $account
                ),
                'link' => $this->completeLink(
                    $transaction,
                    $provider,
                    $identity,
                    $account,
                    $request
                ),
                'reauthentication' => $this->completeReauthentication(
                    $transaction,
                    $provider,
                    $account,
                    $request
                ),
                default => throw $this->invalidExternalIdentity(),
            };
            if (
                $provider->code() === 'line'
            ) {
                app(\App\Domain\Line\Services\V2LineSubjectVault::class)->backfill($identity->subject);
                if ($identity->displayName !== null) $result['user']->forceFill(['display_name' => $identity->displayName])->save();
                $checkFriendship = (bool) config('v2_line.friendship_check_enabled', false);
                if ($transaction->purpose !== 'reauthentication' || $checkFriendship) {
                    $this->lineFriends->reconcileIdentity(
                        $subjectHash,
                        $result['user'],
                        $transaction->request_id,
                        ! $checkFriendship,
                        $subjectHashes
                    );
                }
                app(\App\Domain\Line\Services\V2LineSubjectVault::class)->backfill($identity->subject);
                $userId = (int) $result['user']->id;
                // A new member has no friendship history, including account replacement.
                $before = $conversionUserId !== null && (int) $conversionUserId === $userId
                    ? $conversionBefore : ['is_line_user' => false, 'has_history' => false];
                $conversion->recordTransition($userId, $before, \Carbon\CarbonImmutable::now());
            }
            $transaction->forceFill([
                'status' => 'completed',
                'used_at' => now()->startOfSecond(),
            ])->save();

            return [
                'purpose' => $transaction->purpose,
                'return_path' => $transaction->return_path,
                ...$result,
            ];
        }, 3);
    }

    /**
     * @return array{user: User, session: array{token: string, absolute_expires_at: \DateTimeInterface}}
     */
    private function completeLogin(
        ExternalIdentityTransaction $transaction,
        V2ExternalIdentityProvider $provider,
        V2VerifiedExternalIdentity $identity,
        ?ExternalIdentityAccount $account
    ): array {
        if ($account !== null) {
            $old = User::query()->whereKey($account->user_id)->lockForUpdate()->firstOrFail();
            if ($old->state === V2UserState::Closed && DB::table('account_closures')->where('user_id', $old->id)->where('closure_kind', 'normal')->exists()) {
                $blockedHistory = DB::table('external_identity_accounts as e')->join('account_closures as c', 'c.user_id', '=', 'e.user_id')
                    ->where('e.provider', $account->provider)->where('e.issuer', $account->issuer)->where('e.subject_hash', $account->subject_hash)
                    ->whereIn('c.closure_kind', ['forced', 'financial'])->exists();
                if ($blockedHistory) throw $this->invalidExternalIdentity();
                $account->forceFill(['revoked_at' => now()->startOfSecond(), 'superseded_at' => now()->startOfSecond()])->save();
                $this->history($account, 'unlinked', $transaction->request_id);
                $account = null;
            }
        }
        if ($account !== null && $account->revoked_at === null) {
            $user = User::query()->whereKey($account->user_id)->lockForUpdate()->firstOrFail();
            $this->assertLoginState($user, $provider->code());
            $account->forceFill(['last_authenticated_at' => now()->startOfSecond()])->save();
            $this->history($account, 'authenticated', $transaction->request_id);
            $session = $this->sessions->issue(V2Realm::User, (int) $user->getKey());
            $this->events->record('external_login_succeeded', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => $provider->code(),
            ]);

            return compact('user', 'session');
        }
        if ($account !== null) {
            throw $this->invalidExternalIdentity();
        }
        if (! $identity->hasVerifiedEmail()) {
            $this->events->record('external_email_required', [
                'realm' => 'system',
                'method' => $provider->code(),
                'reason' => 'verified_email_unavailable',
            ]);
            throw new V2AuthenticationException(
                'EXTERNAL_IDENTITY_EMAIL_COMPLETION_REQUIRED',
                422,
                'A verified email is required to complete account creation.'
            );
        }
        $collision = User::query()
            ->where('email_normalized', $identity->emailNormalized)
            ->whereNotNull('email_verified_at')
            ->where('state', '<>', V2UserState::Closed->value)
            ->lockForUpdate()
            ->exists();
        if ($collision) {
            $this->events->record('external_email_conflict', [
                'realm' => 'system',
                'method' => $provider->code(),
                'reason' => 'explicit_link_required',
            ]);
            throw new V2AuthenticationException(
                'EXTERNAL_IDENTITY_LINK_REQUIRED',
                409,
                'Sign in with an existing credential before linking this identity.'
            );
        }

        $qualifiedAt = now()->startOfSecond();
        $user = User::query()->create([
            'email_display' => $identity->emailDisplay,
            'email_normalized' => $identity->emailNormalized,
            'email_verified_at' => $qualifiedAt,
            'first_registration_qualified_at' => $qualifiedAt,
            'password_hash' => $this->passwords->hash($this->tokens->generate()),
            'password_login_enabled' => false,
            'state' => V2UserState::Active,
        ]);
        $this->attributions->attributeNewUserFromAdvertisingCode($user, $transaction->advertising_code_candidate);
        $account = ExternalIdentityAccount::query()->create([
            'user_id' => $user->getKey(),
            'provider' => $provider->code(),
            'issuer' => $provider->issuer(),
            'subject_hash' => $provider->code() === 'line'
                ? app(\App\Domain\Line\Services\V2LineSubjectVault::class)->canonicalHash($identity->subject)
                : $this->correlation->hash($provider->code().'|'.$identity->issuer.'|'.$identity->subject),
            'linked_at' => now()->startOfSecond(),
            'last_authenticated_at' => now()->startOfSecond(),
        ]);
        $this->history($account, 'linked', $transaction->request_id);
        $session = $this->sessions->issue(V2Realm::User, (int) $user->getKey());
        $this->outbox->enqueue(
            'identity.external-user-created',
            'user',
            $user->public_id,
            'identity.external_user.created',
            ['provider' => $provider->code()],
            'external-user-created:'.$account->public_id
        );
        $this->events->record('external_user_created', [
            'realm' => 'user',
            'subject_id' => $user->public_id,
            'method' => $provider->code(),
        ]);

        return compact('user', 'session');
    }

    /**
     * @return array{user: User, session: array{token: string, absolute_expires_at: \DateTimeInterface}}
     */
    private function completeLink(
        ExternalIdentityTransaction $transaction,
        V2ExternalIdentityProvider $provider,
        V2VerifiedExternalIdentity $identity,
        ?ExternalIdentityAccount $account,
        Request $request
    ): array {
        $user = User::query()->whereKey($transaction->user_id)->lockForUpdate()->firstOrFail();
        $this->assertLoginState($user, $provider->code());
        if (
            $account !== null
            || ExternalIdentityAccount::query()
                ->where('user_id', $user->getKey())
                ->where('provider', $provider->code())
                ->exists()
        ) {
            $this->events->record('external_link_rejected', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => $provider->code(),
                'reason' => 'identity_already_bound',
            ]);
            throw new V2AuthenticationException(
                'EXTERNAL_IDENTITY_CONFLICT',
                409,
                'The external identity cannot be linked.'
            );
        }
        $account = ExternalIdentityAccount::query()->create([
            'user_id' => $user->getKey(),
            'provider' => $provider->code(),
            'issuer' => $provider->issuer(),
            'subject_hash' => $provider->code() === 'line'
                ? app(\App\Domain\Line\Services\V2LineSubjectVault::class)->canonicalHash($identity->subject)
                : $this->correlation->hash($provider->code().'|'.$identity->issuer.'|'.$identity->subject),
            'linked_at' => now()->startOfSecond(),
            'last_authenticated_at' => now()->startOfSecond(),
        ]);
        $this->history($account, 'linked', $transaction->request_id);
        $session = $this->lockedBoundSession($transaction, $request);
        $rotated = $this->sessions->rotateLockedUserSession($session);
        $this->outbox->enqueue(
            'identity.external-identity-linked',
            'user',
            $user->public_id,
            'identity.external_identity.linked',
            ['provider' => $provider->code()],
            'external-linked:'.$account->public_id
        );
        $this->events->record('external_link_succeeded', [
            'realm' => 'user',
            'subject_id' => $user->public_id,
            'method' => $provider->code(),
        ]);

        return ['user' => $user, 'session' => $rotated];
    }

    /**
     * @return array{user: User, session: array{token: string, absolute_expires_at: \DateTimeInterface}}
     */
    private function completeReauthentication(
        ExternalIdentityTransaction $transaction,
        V2ExternalIdentityProvider $provider,
        ?ExternalIdentityAccount $account,
        Request $request
    ): array {
        if (
            $account === null
            || $account->revoked_at !== null
            || $account->user_id !== $transaction->user_id
        ) {
            throw $this->invalidExternalIdentity();
        }
        $user = User::query()->whereKey($transaction->user_id)->lockForUpdate()->firstOrFail();
        $this->assertLoginState($user, $provider->code());
        $account->forceFill(['last_authenticated_at' => now()->startOfSecond()])->save();
        $this->history($account, 'authenticated', $transaction->request_id);
        $session = $this->lockedBoundSession($transaction, $request);
        $rotated = $this->sessions->rotateLockedUserSession($session);
        $this->events->record('user_reauthentication_succeeded', [
            'realm' => 'user',
            'subject_id' => $user->public_id,
            'method' => $provider->code(),
        ]);

        return ['user' => $user, 'session' => $rotated];
    }

    private function lockedBoundSession(
        ExternalIdentityTransaction $transaction,
        Request $request
    ): UserSession {
        $current = $this->sessions->sessionIdHash($request, V2Realm::User);
        if ($current === null || ! hash_equals($transaction->user_session_hash, $current)) {
            throw $this->invalidExternalIdentity();
        }
        $session = UserSession::query()
            ->whereKey($current)
            ->where('user_id', $transaction->user_id)
            ->whereNull('revoked_at')
            ->where('idle_expires_at', '>', app(V2SessionPolicy::class)->currentTime())
            ->where('absolute_expires_at', '>', app(V2SessionPolicy::class)->currentTime())
            ->lockForUpdate()
            ->first();
        if ($session === null) {
            throw $this->invalidExternalIdentity();
        }

        return $session;
    }

    private function failTransaction(?int $transactionId): void
    {
        if ($transactionId === null) {
            return;
        }
        try {
            DB::transaction(function () use ($transactionId): void {
                $transaction = ExternalIdentityTransaction::query()
                    ->whereKey($transactionId)
                    ->where('status', 'processing')
                    ->lockForUpdate()
                    ->first();
                if ($transaction !== null) {
                    $transaction->forceFill([
                        'status' => 'failed',
                        'used_at' => now()->startOfSecond(),
                    ])->save();
                }
            }, 3);
        } catch (Throwable) {
            // The original authentication error remains authoritative.
        }
    }

    private function expirePendingTransaction(string $stateHash): void
    {
        try {
            DB::transaction(function () use ($stateHash): void {
                $transaction = ExternalIdentityTransaction::query()
                    ->where('state_hash', $stateHash)
                    ->where('status', 'pending')
                    ->where('expires_at', '<=', V2DatabaseTimestamp::format(now()))
                    ->lockForUpdate()
                    ->first();
                if ($transaction !== null) {
                    $transaction->forceFill([
                        'status' => 'expired',
                        'used_at' => now()->startOfSecond(),
                    ])->save();
                }
            }, 3);
        } catch (Throwable) {
            // The original protocol error remains authoritative.
        }
    }

    private function history(
        ExternalIdentityAccount $account,
        string $action,
        string $requestId
    ): void {
        ExternalIdentityAccountHistory::query()->create([
            'external_identity_account_id' => $account->getKey(),
            'action' => $action,
            'request_id' => $requestId,
            'occurred_at' => V2DatabaseTimestamp::format(now()->startOfSecond()),
            'created_at' => V2DatabaseTimestamp::format(now()->startOfSecond()),
        ]);
    }

    private function assertLoginState(User $user, string $provider): void
    {
        if (! in_array($user->state, [V2UserState::Active, V2UserState::Restricted], true)) {
            $this->events->record('external_login_rejected', [
                'realm' => 'user',
                'subject_id' => $user->public_id,
                'method' => $provider,
                'reason' => 'account_state',
            ]);
            throw $this->invalidExternalIdentity();
        }
    }

    private function provider(string $provider): V2ExternalIdentityProvider
    {
        try {
            return $this->providers->get($provider);
        } catch (V2OidcProtocolException) {
            throw new V2AuthenticationException(
                'EXTERNAL_IDENTITY_UNAVAILABLE',
                503,
                'External identity authentication is unavailable.',
                true,
                30
            );
        }

    }

    private function assertReturnPath(string $returnPath): void
    {
        $allowlist = config('v2_identity.external_identity.return_path_allowlist', []);
        if (
            ! is_array($allowlist)
            || ! str_starts_with($returnPath, '/')
            || str_starts_with($returnPath, '//')
            || parse_url($returnPath, PHP_URL_HOST) !== null
            || ! in_array($returnPath, $allowlist, true)
        ) {
            throw new V2AuthenticationException(
                'INVALID_REDIRECT',
                422,
                'The return path is not allowed.'
            );
        }
    }

    private function requestId(?string $requestId): string
    {
        return is_string($requestId) && Str::isUuid($requestId)
            ? $requestId
            : (string) Str::uuid7();
    }

    private function pkceVerifier(): string
    {
        return $this->base64Url(random_bytes(64));
    }

    private function base64Url(string $value): string
    {
        return rtrim(strtr(base64_encode($value), '+/', '-_'), '=');
    }

    private function protocolEvent(string $reason): string
    {
        return match ($reason) {
            'nonce_rejected' => 'oidc_nonce_rejected',
            'authorization_code_rejected' => 'oidc_pkce_rejected',
            'invalid_signature_or_claims',
            'invalid_identity_claims',
            'unsupported_algorithm',
            'missing_key_id',
            'unknown_key_id',
            'invalid_jwks' => 'oidc_signature_rejected',
            'provider_transport_failed',
            'provider_rate_limited',
            'provider_unavailable',
            'line_verify_rejected',
            'jwks_unavailable',
            'provider_configuration_unavailable' => 'oidc_provider_failure',
            default => 'oidc_state_rejected',
        };
    }

    private function invalidRequest(): V2AuthenticationException
    {
        return new V2AuthenticationException(
            'INVALID_REQUEST',
            422,
            'The external identity request is invalid.'
        );
    }

    private function invalidExternalIdentity(): V2AuthenticationException
    {
        return new V2AuthenticationException(
            'EXTERNAL_IDENTITY_AUTHENTICATION_FAILED',
            401,
            'The external identity request could not be completed.'
        );
    }
}
