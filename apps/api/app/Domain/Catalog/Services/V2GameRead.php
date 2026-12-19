<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use Carbon\CarbonImmutable;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

final class V2GameRead
{
    public static function returns(string $parent, ?CarbonImmutable $at = null): array
    {
        $end = ($at ?? CarbonImmutable::parse(DB::scalar('SELECT clock_timestamp()')))->setTimezone('Asia/Tokyo')->startOfDay();
        $start = $end->subDays(7);
        $window = ['startAt' => $start->toIso8601String(), 'endExclusive' => $end->toIso8601String(), 'unit' => '%'];
        $result = [0 => $window + ['count' => '0', 'consumedCoin' => '0', 'exchangePoints' => '0',
            'percent' => null, 'displayPercent' => null]];
        // Integer quotient at each precision independently. No float or double rounding.
        $rows = DB::select(<<<'SQL'
            SELECT bet, n::text, paid::text, score::text,
                (div(score*200000000000000000000+paid,2*paid)*0.000000000000000001)::numeric(60,18)::text AS raw,
                (div(score*2000+paid,2*paid)*0.1)::numeric(60,1)::text AS shown
            FROM (
                SELECT bet,sum(rounds) n,sum(bet::numeric*rounds) paid,sum(points) score
                FROM game_daily_returns WHERE parent_id=? AND business_day>=? AND business_day<?
                GROUP BY bet HAVING sum(rounds)>0
            ) totals
            SQL, [$parent, $start->toDateString(), $end->toDateString()]);
        foreach ($rows as $r) {
            $result[$r->bet] = $window + ['count' => $r->n, 'consumedCoin' => $r->paid,
                'exchangePoints' => $r->score, 'percent' => $r->raw, 'displayPercent' => $r->shown];
        }

        return $result;
    }

    private static function missing(): never
    {
        throw new V2CatalogException('GAME_NOT_FOUND', 404, '対象が見つかりません。');
    }

    private static function invalid(): never
    {
        throw new V2CatalogException('INVALID_GAME_INPUT', 422, '取得条件を確認してください。');
    }

    private static function image(object $row): ?array
    {
        if (! $row->is_public || $row->archived_at || $row->media_type !== 'image') {
            return null;
        }

        return ['id' => $row->public_id, 'path' => '/api/v2/content/assets/'.$row->public_id,
            'checksum_sha256' => $row->checksum_sha256, 'media_type' => 'image',
            'mime_type' => $row->mime_type, 'alt_text' => $row->alt_text];
    }

    private static function images(Collection $parents): Collection
    {
        return DB::table('catalog_presentation_assets')->whereIn('public_id', $parents->pluck('presentation_asset_id'))
            ->get()->mapWithKeys(fn ($a) => [$a->public_id => self::image($a)]);
    }

    // Only the current publication is read. A pending release cannot make a parent visible.
    public function published(string $id, ?array $lineup): array
    {
        return DB::transaction(function () use ($id, $lineup) {
            $query = DB::table('game_parents')->where('id', $id);
            $p = $query->lockForUpdate()->first();
            if (! $p?->current_id) {
                self::missing();
            }
            $at = CarbonImmutable::parse(DB::scalar('SELECT clock_timestamp()'));
            $p = self::observe($p, $at);
            if ($lineup !== null) {
                return $this->lineup($p, $lineup);
            }
            $state = ['title' => $p->title, 'thumbnail' => self::images(collect([$p]))->get($p->presentation_asset_id),
                'publicState' => $p->public_state, 'stateVersion' => $p->state_version, 'publicationRevisionId' => $p->current_id];
            if ($p->public_state === 'ended') {
                return $state;
            }
            $rates = self::returns($p->id, $at);
            $bets = DB::table('game_details')->where('release_id', $p->current_id)->orderBy('sort_order')->orderBy('gacha_id')
                ->get()->map(fn ($t) => ['betCoin' => $t->price_points, 'available' => $p->public_state === 'selling' && $t->available,
                    'actualReturn' => $rates[$t->price_points] ?? $rates[0], 'showLineup' => $t->show_lineup]);

            return $state + ['description' => $p->description, 'notices' => $p->notices, 'howToPlay' => $p->how_to_play,
                'importantNotes' => $p->important_notes, 'publishStartAt' => CarbonImmutable::parse($p->publish_start_at)->toISOString(),
                'publishEndAt' => $p->publish_end_at ? CarbonImmutable::parse($p->publish_end_at)->toISOString() : null,
                'bets' => $bets];
        });
    }

    // Call with the parent row locked. The existing game_advance trigger owns the sequence.
    public static function observe(object $p, CarbonImmutable $at): object
    {
        if (DB::scalar('SELECT game_state(p,?) FROM game_parents p WHERE id=?', [$at->toISOString(), $p->id]) === $p->public_state) {
            return $p;
        }
        $query = DB::table('game_parents')->where('id', $p->id);
        $query->update(['public_state' => DB::raw('public_state')]);

        return $query->firstOrFail();
    }

    private static function paging(array $params, bool $history): array
    {
        $limit = $params['limit'] ?? '20';
        $cursor = $params['cursor'] ?? null;
        $category = $params['category'] ?? null;
        if (array_diff(array_keys($params), $history ? ['limit', 'cursor'] : ['limit', 'cursor', 'category'])
            || ! is_string($limit) || ! preg_match('/\A(?:[1-9][0-9]?|100)\z/', $limit)
            || ($category !== null && (! is_string($category) || strlen($category) > 128 || ! preg_match('/\A[a-z0-9]+(?:-[a-z0-9]+)*\z/', $category)))
            || ($cursor !== null && (! is_string($cursor) || ($history && ! Str::isUuid($cursor))))) {
            self::invalid();
        }

        return [(int) $limit, $cursor, $category];
    }

    private static function expiredCursor(): never
    {
        throw new V2CatalogException('GAME_CURSOR_EXPIRED', 422, '一覧を先頭から再取得してください。');
    }

    private static function listCursor(?string $category, int $offset, string $ordering): string
    {
        return 'g1.'.$offset.'.'.hash('sha256', ($category ?? '').':'.$offset.':'.$ordering);
    }

    public function listing(array $params): array
    {
        [$limit, $cursor, $category] = self::paging($params, false);
        $offset = 0;
        if ($cursor !== null) {
            if (Str::isUuid($cursor)) {
                self::expiredCursor();
            }
            if (! preg_match('/\Ag1\.([1-9][0-9]{0,8})\.[0-9a-f]{64}\z/', $cursor, $match)) {
                self::invalid();
            }
            $offset = (int) $match[1];
        }
        $list = DB::table('game_parents as p')->whereNotNull('p.current_id')->where('p.ended', false)
            ->whereRaw('p.publish_start_at<=statement_timestamp() AND (p.publish_end_at IS NULL OR p.publish_end_at>statement_timestamp())')
            ->leftJoin('catalog_categories as c', fn ($join) => $join->on('c.public_id', '=', 'p.category_id')->where('c.is_visible', true))
            ->when($category !== null, fn ($q) => $q->where('c.slug', $category));
        // Detect moves on either side of the boundary. The uncorrelated aggregate
        // and the page share one PostgreSQL statement snapshot and timestamp.
        $ordering = (clone $list)->selectRaw(<<<'SQL'
            encode(sha256(convert_to(string_agg(p.id::text || ':' || p.sort_order::text,
                ',' ORDER BY p.sort_order,p.id), 'UTF8')), 'hex')
            SQL);
        $rows = $list->orderBy('p.sort_order')->orderBy('p.id')->offset($offset)->limit($limit + 1)
            ->select(['p.id', 'p.title', 'p.sort_order', 'p.presentation_asset_id', 'c.public_id as category', 'c.slug',
                'c.display_name', 'c.description', DB::raw('game_state(p,statement_timestamp()) as state'),
                DB::raw('(select min(price_points) from game_details where release_id=p.current_id) as minimum'),
                DB::raw('(select max(price_points) from game_details where release_id=p.current_id) as maximum')])
            ->selectSub($ordering, 'ordering')->get();
        if ($cursor !== null && ($rows->isEmpty() || $cursor !== self::listCursor($category, $offset, $rows->first()->ordering))) {
            self::expiredCursor();
        }
        $page = $rows->take($limit);
        $images = self::images($page);
        $tags = DB::table('game_tags as link')->join('catalog_tags as t', 't.public_id', '=', 'link.tag_id')
            ->whereIn('link.parent_id', $page->pluck('id'))->where('t.is_visible', true)->orderBy('t.sort_order')->orderBy('t.public_id')
            ->get(['link.parent_id', 't.public_id as id', 't.slug', 't.display_name as name'])->groupBy('parent_id');

        return ['nextCursor' => $rows->count() > $limit ? self::listCursor($category, $offset + $limit, $rows->first()->ordering) : null,
            'items' => $page->map(fn ($p) => ['id' => $p->id, 'title' => $p->title, 'thumbnail' => $images->get($p->presentation_asset_id),
                'minBetCoin' => $p->minimum, 'maxBetCoin' => $p->maximum, 'sortOrder' => $p->sort_order, 'publicState' => $p->state,
                'category' => $p->category ? ['id' => $p->category, 'slug' => $p->slug, 'name' => $p->display_name, 'description' => $p->description] : null,
                'tags' => $tags->get($p->id, collect())->map(fn ($t) => ['id' => $t->id, 'slug' => $t->slug, 'name' => $t->name])])];
    }

    public function history(int $user, array $params): array
    {
        [$limit, $cursor] = self::paging($params, true);
        $list = DB::table('game_rounds as g')->where('g.user_id', $user);
        if ($cursor) {
            $at = (clone $list)->where('g.id', $cursor)->value('g.occurred_at');
            if (! $at) {
                self::invalid();
            }
            $list->whereRaw('(g.occurred_at,g.id) < (?::timestamptz,?::uuid)', [$at, $cursor]);
        }
        $rows = $list->join('game_parents as p', 'p.id', '=', 'g.parent_id')
            ->join('draw_results as r', 'r.id', '=', 'g.draw_result_id')
            ->join('catalog_gacha_version_prizes as v', 'v.id', '=', 'r.gacha_version_prize_id')
            ->leftJoin('catalog_gacha_version_prize_display as d', 'd.gacha_version_prize_id', '=', 'v.id')
            ->orderByDesc('g.occurred_at')->orderByDesc('g.id')->limit($limit + 1)
            ->get(['g.id', 'p.title', 'g.bet', 'g.grade_label', 'g.score', 'g.occurred_at', DB::raw('coalesce(d.display_name,v.display_name) as name')]);
        $page = $rows->take($limit);

        return ['nextCursor' => $rows->count() > $limit ? $page->last()->id : null,
            'items' => $page->map(fn ($g) => ['type' => 'game', 'roundId' => $g->id, 'title' => $g->title,
                'betCoin' => $g->bet, 'occurredAt' => CarbonImmutable::parse($g->occurred_at)->toISOString(),
                'name' => $g->name, 'gradeLabel' => $g->grade_label, 'exchangePoints' => $g->score])];
    }

    private function lineup(object $p, array $params): array
    {
        if ($p->public_state === 'ended') {
            self::missing();
        }
        $bet = $params['betCoin'] ?? null;
        $revision = $params['publicationRevisionId'] ?? null;
        if (count($params) !== 2 || ! is_string($bet) || ! preg_match('/\A[1-9][0-9]{0,9}\z/', $bet)
            || (int) $bet > 2147483647 || ! is_string($revision) || ! Str::isUuid($revision)) {
            self::invalid();
        }
        if ($p->current_id !== strtolower($revision)) {
            throw new V2CatalogException('GAME_REVISION_CHANGED', 409, '詳細を再取得してください。');
        }
        $tier = DB::table('game_details')->where('release_id', $p->current_id)->where('price_points', $bet)->first();
        if (! $tier) {
            self::missing();
        }
        if (! $tier->show_lineup) {
            return ['visible' => false];
        }
        $prizes = DB::table('catalog_gacha_version_prizes as v')
            ->join('catalog_presentation_assets as a', 'a.id', '=', 'v.presentation_asset_id')
            ->leftJoin('catalog_gacha_version_prize_display as d', 'd.gacha_version_prize_id', '=', 'v.id')
            ->where('v.gacha_version_id', $tier->version_id)->where('v.is_visible', true)
            ->orderBy('v.sort_order')->orderBy('v.id')
            ->get(['a.*', 'v.game_rank', 'v.exchange_points', 'd.grade_label', DB::raw('coalesce(d.display_name,v.display_name) as name')])
            ->map(fn ($v) => ['name' => $v->name, 'gradeLabel' => $v->grade_label, 'rank' => $v->game_rank,
                'exchangePoints' => $v->exchange_points, 'image' => self::image($v)]);

        return ['visible' => true, 'publicationRevisionId' => $p->current_id, 'betCoin' => (int) $bet, 'prizes' => $prizes];
    }
}
