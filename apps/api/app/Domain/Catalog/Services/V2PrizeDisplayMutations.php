<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Domain\Identity\Contracts\V2AdminAuthorizationContext;
use App\Domain\Identity\Enums\V2Permission;
use App\Domain\Reporting\Services\V2CsvWriter;
use Illuminate\Support\Facades\DB;

trait V2PrizeDisplayMutations
{
    private function displayParents(string $gachaId, string $versionId, bool $lock): array
    {
        $gacha = $this->find('catalog_gachas', $gachaId, $lock);
        $version = $this->find('catalog_gacha_versions', $versionId, $lock);
        if ((int) $version->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }

        return [$gacha, $version];
    }

    public function updatePrizeDisplay(V2AdminAuthorizationContext $context, string $gachaId, string $versionId, string $prizeId, string $key, array $input): array
    {
        $admin = $this->authorization->authorizePermission($context, V2Permission::ManageCatalog);
        $revision = $input['expected_revision'] ?? null;
        unset($input['expected_revision']);
        if (! is_int($revision) || $revision < 0) {
            throw $this->validationException();
        }
        $changes = V2PrizeDisplay::values($input, false);

        return $this->execute($context, $admin, 'prize_display', 'update', $key,
            compact('gachaId', 'versionId', 'prizeId', 'changes', 'revision'), 200,
            function () use ($admin, $gachaId, $versionId, $prizeId, $changes, $revision): object {
                [$gacha, $version] = $this->displayParents($gachaId, $versionId, true);
                $row = V2PrizeDisplay::rows($version->id)->where('p.public_id', $prizeId)->first();
                if ($row === null) {
                    throw $this->notFound();
                }
                if ((int) $row->revision !== $revision) {
                    throw new V2CatalogException('CATALOG_REVISION_CONFLICT', 409, '景品の表示が変更されています。再取得してください。');
                }

                return (object) V2PrizeDisplay::save($row, $changes, $admin, $gacha, $version);
            }, false, fn (object $row): array => (array) $row);
    }

    public function previewPrizeDisplay(V2AdminAuthorizationContext $context, string $gachaId, string $versionId, array $input): array
    {
        $this->authorization->authorizePermission($context, V2Permission::ManageCatalog);
        $csv = $this->displayCsv($input, false);

        return DB::transaction(function () use ($gachaId, $versionId, $csv): array {
            [, $version] = $this->displayParents($gachaId, $versionId, false);

            return $this->displayPlan($version, $csv)['public'];
        });
    }

    public function applyPrizeDisplay(V2AdminAuthorizationContext $context, string $gachaId, string $versionId, string $key, array $input): array
    {
        $admin = $this->authorization->authorizePermission($context, V2Permission::ManageCatalog);
        $csv = $this->displayCsv($input, true);
        $checksum = $input['plan_checksum'];

        return $this->execute($context, $admin, 'prize_display_csv', 'update', $key,
            ['gacha_id' => $gachaId, 'version_id' => $versionId, 'file_sha256' => $csv['sha256'], 'plan_checksum' => $checksum], 200,
            function () use ($gachaId, $versionId, $csv, $checksum, $admin): object {
                [$gacha, $version] = $this->displayParents($gachaId, $versionId, true);
                $plan = $this->displayPlan($version, $csv);
                if (! hash_equals($plan['public']['plan_checksum'], $checksum)) {
                    throw new V2CatalogException('CATALOG_PRIZE_IMPORT_PLAN_STALE', 409, 'もう一度プレビューしてください。');
                }
                foreach ($plan['changes'] as [$row, $patch]) {
                    V2PrizeDisplay::save($row, $patch, $admin, $gacha, $version);
                }

                return (object) ['id' => $version->public_id, 'changed_count' => count($plan['changes'])];
            }, false, fn (object $row): array => (array) $row);
    }


    private function displayCsv(array $input, bool $apply): array
    {
        try {
            return app(V2PrizeImportCsv::class)->parse($input, $apply, true);
        } catch (V2CatalogException $exception) {
            $errors = [];
            foreach ($exception->details['errors'] as $error) {
                $errors[] = ['行' => $error['row'], '管理ID' => '', '理由' => $error['message']];
            }
            $this->displayCsvError($errors, $exception->details);
        }
    }

    private function displayCsvError(array $errors, array $details = []): never
    {
        $stream = fopen('php://temp', 'w+b');
        app(V2CsvWriter::class)->write($stream, ['行', '管理ID', '理由'], $errors);
        rewind($stream);
        $errorCsv = stream_get_contents($stream);
        fclose($stream);
        throw new V2CatalogException('CSV_VALIDATION_FAILED', 422, 'CSVを確認してください。', [
            ...$details, 'error_count' => count($errors), 'error_csv_base64' => base64_encode($errorCsv),
        ]);
    }

    private function displayPlan(object $version, array $csv): array
    {
        $rows = V2PrizeDisplay::rows($version->id)->whereIn('p.external_id', array_column(array_column($csv['rows'], 'values'), '管理ID'))
            ->get()->keyBy('external_id');
        $changes = $summary = $seen = $errors = [];
        foreach ($csv['rows'] as $record) {
            $values = $record['values'];
            $id = $values['管理ID'];
            $row = $rows->get($id);
            try {
                if (! $row || isset($seen[$id])) {
                    throw new V2CatalogException('CSV_VALIDATION_FAILED', 422, $row ? '管理IDが重複しています。' : 'この版に管理IDがありません。');
                }
                $seen[$id] = true;
                $input = [];
                foreach (['グレード' => 'grade_label', 'カード名' => 'display_name'] as $column => $field) {
                    if (array_key_exists($column, $values)) {
                        $input[$field] = $values[$column];
                    }
                }
                $before = ['grade_label' => $row->grade_label, 'display_name' => $row->display_name];
                $patch = V2PrizeDisplay::values($input, (bool) $row->exchange_only);
                $after = array_replace($before, $patch);
                $summary[] = ['id' => $row->public_id, 'external_id' => $id, 'registered_name' => $row->registered_name,
                    'revision' => (int) $row->revision, 'before' => $before, 'after' => $after];
                if ($before !== $after) {
                    $changes[] = [$row, $patch];
                }
            } catch (V2CatalogException $exception) {
                $errors[] = ['行' => $record['row'], '管理ID' => $id, '理由' => $exception->getMessage()];
            }
        }
        if ($errors !== []) {
            $this->displayCsvError($errors);
        }
        $checksum = hash('sha256', json_encode([$version->public_id, $csv['sha256'], $summary], JSON_THROW_ON_ERROR));

        return ['public' => ['rows' => $summary, 'plan_checksum' => $checksum], 'changes' => $changes];
    }
}
