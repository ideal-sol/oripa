<?php

namespace App\Domain\Draw\Services;

use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

final class V2GameSelection
{
    public function __construct(private V2CryptographicRandomSource $random) {}

    /** The master prize can outlive its membership in this exact published table. */
    public static function published(string $release): Builder
    {
        return DB::table('game_details as d')
            ->join('catalog_gachas as g', 'g.id', '=', 'd.gacha_id')
            ->join('catalog_probability_stages as s', 's.probability_version_id', '=', 'd.probability_id')
            ->join('catalog_probability_entries as e', 'e.probability_stage_id', '=', 's.id')
            ->join('catalog_gacha_version_prizes as v', 'v.id', '=', 'e.gacha_version_prize_id')
            ->join('catalog_prizes as p', 'p.id', '=', 'v.prize_id')
            ->where('d.release_id', $release)->where('d.available', true)->where('s.code', '__game_fixed_v1')
            ->whereColumn('g.game_parent_id', 'd.parent_id')->whereColumn('p.gacha_id', 'd.gacha_id')
            ->whereColumn('v.gacha_version_id', 'd.version_id');
    }

    public function pick(object $detail, ?object $fixed): array
    {
        $stage = DB::table('catalog_probability_stages')->where('probability_version_id', $detail->probability_id)
            ->where('code', '__game_fixed_v1')->sole();
        $entries = DB::table('catalog_probability_entries as e')
            ->join('catalog_gacha_version_prizes as vp', 'vp.id', '=', 'e.gacha_version_prize_id')
            ->join('catalog_prizes as p', 'p.id', '=', 'vp.prize_id')
            ->where('vp.gacha_version_id', $detail->version_id)->where('e.probability_stage_id', $stage->id)
            ->orderBy('e.sort_order')->get(['vp.id', 'p.public_id', 'e.rate_units']);
        $ticket = $this->random->integer(0, 999_999_999_999);
        $total = 0;
        $selected = null;
        foreach ($entries as $entry) {
            $total += $entry->rate_units;
            if ($fixed ? $entry->public_id === $fixed->prize_id : $ticket < $total) {
                $selected ??= $entry->id;
            }
        }
        if ($total !== 1_000_000_000_000 || ! $selected) {
            throw new \LogicException('Game prize distribution unavailable.');
        }
        return [$stage, $ticket, $selected];
    }
}
