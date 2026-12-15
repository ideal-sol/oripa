<?php
// Inside the pinned dependency image only. No application bootstrap, network or database.
use Illuminate\Container\Container;
use Illuminate\Database\Capsule\Manager;
use Illuminate\Support\Facades\Facade;

require '/var/www/backend/vendor/autoload.php';

$manager = new Manager(new Container);
$manager->addConnection(['driver' => 'pgsql', 'database' => 'offline', 'prefix' => '']);
$app = $manager->getContainer();
$app->instance('db', $manager->getDatabaseManager());
$app->bind('db.schema', static fn () => $manager->getConnection()->getSchemaBuilder());
Facade::setFacadeApplication($app);
$connection = $manager->getConnection();
$connection->setPdo(static fn () => throw new LogicException('Offline migration only'));
$file = '/tmp/selected.php';
file_put_contents($file, stream_get_contents(STDIN));
$queries = $connection->pretend(static function () use ($file): void {
    $migration = require $file;
    if (! $migration instanceof Illuminate\Database\Migrations\Migration ||
        ! $migration->withinTransaction || $migration->getConnection() !== null) {
        throw new LogicException('Requires a transactional default connection');
    }
    $migration->up();
});
echo json_encode(array_column($queries, 'query'), JSON_THROW_ON_ERROR);
