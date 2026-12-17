<?php

namespace Tests\V2\Fixtures;

trait DrawSnapshotAssertions
{
    /** These fixtures use prizes without a grade in the library. */
    private function assertDrawMatchesUngradedSnapshot(array $response, string $stored): void
    {
        $expected = json_decode($stored, true, flags: JSON_THROW_ON_ERROR);
        foreach (['results', 'high_rank_results', 'prize_counts'] as $collection) {
            foreach ($expected[$collection] as $index => $item) {
                if (isset($item['prize'])) {
                    self::assertArrayNotHasKey('grade_label', $item['prize']);
                    $expected[$collection][$index]['prize']['grade_label'] = null;
                }
            }
        }
        self::assertEquals($expected, $response);
    }
}
