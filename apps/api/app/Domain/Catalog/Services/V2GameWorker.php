<?php

namespace App\Domain\Catalog\Services;

use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Throwable;

final class V2GameWorker
{
    public function __construct(private V2GameRelease $release) {}

    public function claim(): ?object
    {
        return DB::transaction(function () {
            $job = DB::table('game_schedules')->whereRaw("scheduled_at <= clock_timestamp()
                AND (status='scheduled' OR (status='processing' AND lease_expires_at<=clock_timestamp()))")
                ->orderBy('scheduled_at')->lock('FOR UPDATE SKIP LOCKED')->first();
            if (! $job) {
                return null;
            }
            $token = (string) Str::uuid7();
            DB::table('game_schedules')->where('id', $job->id)->update(['status' => 'processing', 'claim_token' => $token,
                'lease_expires_at' => DB::raw("clock_timestamp()+interval '60 seconds'")]);

            return (object) ['parent' => $job->parent_id, 'id' => $job->id, 'token' => $token];
        });
    }

    private function validLease(object $job, string $now): bool
    {
        return DB::scalar('SELECT ?::timestamptz < ?::timestamptz', [$now, $job->lease_expires_at]);
    }

    public function complete(object $claim, bool $failure = false): bool
    {
        return DB::transaction(function () use ($claim, $failure) {
            $p = DB::table('game_parents')->where('id', $claim->parent)->lockForUpdate()->firstOrFail();
            $job = $this->release->pending($p->id, true);
            if ($job?->id !== $claim->id || $job->status !== 'processing' || $job->claim_token !== $claim->token) {
                return false;
            }
            $r = DB::table('game_releases')->where('id', $job->release_id)->firstOrFail();
            $issue = V2GameLifecycle::issue($p, $r->build_id, $p->recovery_id, true);
            $build = DB::table('game_builds')->where('id', $r->build_id)->firstOrFail();
            $tiers = $this->release->lockTiers($p->id, $r->id);
            $issues = $this->release->referenceIssues($p, $tiers, true, $r);
            $now = DB::scalar('SELECT clock_timestamp()');
            if (! $this->validLease($job, $now)) {
                return false;
            }
            $reason = match (true) {
                $p->ended => 'ended',
                $p->current_id !== $job->expected_id => 'stale',
                ! $this->release->within($p, $now) => 'outside_period',
                ! $build->enabled => 'disabled',
                $issue !== null => 'incompatible',
                count($tiers) !== $r->tier_count => 'incomplete',
                $issues !== [] => str_starts_with(array_key_first($issues), 'invalid_prize_') ? 'invalid_prize' : array_key_first($issues),
                $failure => 'execution_failed',
                default => null,
            };
            if (! $reason) {
                $this->release->activate($p, $r->id);
            }
            $status = $reason ? 'expired' : 'completed';
            $this->release->finish($job, $status, $reason);
            DB::table('game_parents')->where('id', $p->id)->increment('revision');
            V2GameCatalog::event($p->id, null, $status, $r->id.' '.$reason.($reason === 'incompatible' ? ' '.$issue : ''));
            // Roll the entire write back if the lease expired while waiting on another row.
            $finished = DB::scalar('SELECT clock_timestamp()');
            if (! $this->validLease($job, $finished) || (! $reason && ! $this->release->within($p, $finished))) {
                throw new \RuntimeException('Game publication window closed.');
            }

            return true;
        });
    }

    public function run(): void
    {
        for ($i = 0; $i < 20 && ($claim = $this->claim()); $i++) {
            try {
                $this->complete($claim);
            } catch (Throwable $e) {
                $this->complete($claim, true);
                throw $e;
            }
        }
    }
}
