# オリポケ / オリパV2 — NEW Production 標準反映手順書（Canonical Release Runbook）

**v1.2案（制定 2026-10-20、改訂 2026-12-08）**。対象はPlatformと承認済みStorefront。正式採用はレビュー・Merge後とし、NEWホストへの配備と個別ReleaseのGOは別途行う。

## 1. 担当交代時の起点

ChatGPT本番反映担当と以下の各Codexは、担当Repositoryの最新mainのAGENTS.md、Platform最新mainの本書、現行Governance・Release Gate、最新の本番状態Handoffを読む。Handoffの実測状態と今回の差分から下表の適用行を選び、最後に完了した工程の次から進める。チャット履歴や過去のGOを権限の根拠にしない。

| 担当 | 作業範囲 |
|---|---|
| OLD・Platform Source Codex | Platform RepositoryのSource、Authority、PR、CI、Mergeを担当し、既存GitHub Actionsで正式Artifactを発行する。 |
| OLD・Storefront Source Codex | 担当Site RepositoryのStorefront Source、Authority、PR、CI、Mergeを担当し、既存GitHub Actionsで正式Artifactを発行する。 |
| NEW本番Codex | 正式Artifactを取得・検証し、非稼働Stage、Readiness、Drain、Writer Fence、限定Migration、Runtime切替、Health、Handoffを担当する。NEWサーバーでのSource改修・PR・Merge・local Buildは禁止。 |
| ChatGPT本番反映担当 | 本書に沿って工程ごとの担当を選び、標準指示を出す。進捗と証跡を引き継ぎ、Human判断が必要な事項をまとめる。 |

通常Human作業は、最終Readiness・一括GO、必要時のALBメンテナンス切替、必要時のDB Snapshot取得、ブラウザ確認・ALB解除の4項目。Codexが準備とその他の通常操作を担当する。秘密値の新規登録・交換・注入、DB Restore、結果不明の決済処理、重大な金融・法務・会計・provider判断、初回商用GOは既存のHuman権限に従う。例外が必要なら停止前に一括GOへ集約する。

## 2. 共通フローと工程別の指示

各行の「標準指示」をその工程の指示本文として使う。工程1で対象と依存関係を確定し、以降は対象ごとに直前の適用行の完了と当該行の開始条件を確認する。PlatformとStorefrontの独立したSource・Authority・Artifact作業は並行できる。NEWの非稼働Stageも対象の正式Artifactと依存条件が揃ったものから並行できる。全対象のStage・Readinessを工程5の前に集約する。完了欄を満たせば次の適用行へ進む。一括GO後はHumanの担当地点と実障害だけで待つ。省略は工程1で根拠をHandoffへ記録する。

| 工程・担当 | 開始条件 | 標準指示（既存経路で行う操作） | 完了・次へ渡す証跡 | HOLD条件 |
|---|---|---|---|---|
| 1 対象確定・Codex | 最新Handoffと反映依頼あり | 差分、依存、契約互換性から更新・据置サービス、ENVキー名、機能状態、適用工程と復旧点を固定する | Scope、パターン、受入結果・条件 | 稼働状態・範囲・復旧点不明 |
| 2 Production Authority・各OLD Source Codex | Scope確定 | 承認済みSource／Tree、契約来歴、Workflow Authorityを区別し、正式Authorityの保護PR経路を使う | Sourceの承認、Tree一致、下記のRepository別Authority検証証跡 | 当該経路の必須証跡不足・不成功、Authority移動・Tree不一致 |
| 3 正式Artifact・各OLD Source Codex | 対象Repositoryの工程2成立、発行権限あり | 一致する有効な正式Artifactを再利用。欠ける対象だけ既存GitHub Actionsの正式BuildをDispatchしてVerifyする | Source・Authorityに結び付くArtifact ID、digest、Image／Build ID、対象アーキテクチャ、必須Security結果 | PR検証用のみ、digest不一致、Security Gate未成立 |
| 4 非稼働Stage・Codex | 検証済みArtifactあり | 対象のみ既存経路で非稼働Stage。現行版・復旧資産、対象別Health、旧状態との互換、必要なFence・実行器版のOLD Test証跡を照合する | Stage同一性と最終Readiness、Human作業・例外・予想停止範囲を一括提示 | 経路未配備、権限不足、未検証の操作、必要な資産不足 |
| 5 一括GO・ALB切替・Human | 工程4完了 | 固定した反映内容・Migration・例外を一括承認し、停止対象ならALBをメンテナンスへ切り替える | 対象に結び付くGO、必要時はメンテナンス応答確認 | 未承認・対象変更・流入遮断失敗 |
| 6 金融Drain・Writer Fence・Codex | GO、必要な流入遮断成立 | 対象Timerの新規起動を抑止し、処理中の決済・送信・PutをDrain。内部・外部Writerの停止と再起動抑止を既存経路で確認する | 対象処理の確定・未確定数、Writer停止状態、復帰対象 | 未確定の外部結果、書込継続、Fence喪失 |
| 7 DB Snapshot・Human | 必要なDrainとFence成立 | Humanが対象DBの新規Manual Snapshotを取得。Codexは限定状態照会またはHuman取得証跡で対象・取得時点・availableを照合する | Fence後の該当Snapshot available | 別DB、未完了、取得後の書込 |
| 8 固定Migration・Codex | 個別Releaseの一括GO、工程6・7成立、限定経路導入済み | §4の照合後、対象ファイルだけを指定順で適用し、各結果と終了状態を確認する | 承認済みLedger遷移、Schema・データ整合性、完了記録 | 差異・例外・状態不明で即停止。自動再試行禁止 |
| 9 Runtime切替・Codex | Stage・GO成立、適用対象なら工程8完了 | Stage済みのAPI→Health→依存サービス・Storefront→Worker／Timerの順で対象だけ切替。承認済み機能状態・起動状態へ戻す | 各版、必要なAPI・DB・Redis・Storage Health、Worker／Timer復帰確認 | 対象違い、継続的Health異常、復帰不能 |
| 10 ブラウザ確認・ALB解除・Human | 技術Health成立 | 対象画面・必要なログイン操作を確認し、使用したALBメンテナンスを解除する | Human受入と通常流入復帰、または適用外理由 | 受入失敗・流入復帰失敗 |
| 11 最終確認・Handoff更新・Codex | 対象受入・流入復帰 | 通常経路のHealth、実際の稼働版・Ledger・機能状態と残課題を確認し、既存の本番状態Handoffを更新する | §6形式の完了報告、証跡、復旧資産、次担当の開始点 | 実測不一致は未完了として引き継ぐ |

**工程2から3への移行条件**。各Repositoryの正式Workflowが要求するAuthorityをDispatch前に照合し、対象SHAと証跡を引き渡す。

- Platformは、現行protected mainのWorkflow Authority SHAでRequired 5 checksがすべて成功し、固定Runtime SourceのReviewed HEADでもRequired Checksが成功していることを確認する。
  工程3では新規・再利用とも、正式Artifactの実物照合後にOLD Platform担当が現行protected main版の[候補別依存判定](../ci/README.md#platform-production-dependency-decision)を実行する。元の監査・判定と今回の判定を併記し、限定受容は未修正のまま期限・取消・適用条件を再確認する。HOLD・未判定では次に進まない。実Image検査、Critical／High、Defect Gate、他の必須条件は引き続き個別に確認する。受容による本番GOはない。
- Storefrontは既存の `production-provenance` に従い、固定SourceのReviewed HEADとTree・Required Checksを照合する。現行mainに対象Checkが1件でもあれば、同じSHAでRequired Checksがすべて成功するまで待つ。対象Checkが0件の場合だけ、同経路が特定する正式なMerge済みPRのReviewed HEADが現行mainと同一Treeで、Required Checks成功済みであることを確認し、その証跡を再利用する。この場合はmain CIを追加実行しない。

工程6の判定単位は対象サービスの仕事と書込能力。Mail／SMSのアイドルポーリングだけで金融処理中とは判定しない。freeze前後でPID一致を求めず、対象unit・containerの停止、新規処理の抑止、処理中件数と外部結果を照合する。不明分を消すための再送・削除は禁止。

12月8日はHumanの会話上の一括GOについて、管理側Codexが原文・計画SHA・両Artifact ID・承認条件の一致するイベントが1件であることを照合し、既存の保護領域に排他的に新規作成して読み戻した。承認するのはHuman、Codexの作業は確認と記録である。専用のGO発行サービスを追加しない。原本の `expires_at: null` と `valid_until: completion of this same release` は、Site、Release ID、承認済みSource・Artifact、固定計画・範囲、承認者・承認時刻に結び付く。同一作業のHOLD・中断・正式復旧をまたいで時間失効しない。完了、Human取消、中止、対象変更で終了する。安全条件を失えば停止して復旧可否を照合する。Artifactの取得可能性、Security限定受容、取引期限、処理タイムアウトと実測は各工程で確認する。新Imageは正式Security Gateを通し、同一Imageの利用範囲拡大は変更範囲を停止前に評価する。

工程6の前に既存の反映用flockを取得する。12月8日はCodexの専用TTYで取得・保持し、通常公開後の確認を終えて同じTTYで解放した。Humanのロック専用端末は不要。各再開・切替前に元のロック所有プロセスと取得時の識別情報を照合する。端末切断・所有者変更・ロック喪失時は後続操作を停止し、進行中の要求、Writer・Runtime・流入の状態を照合する。再取得だけで連続保護を認定しない。Migration用ロックは反映全体の排他とは別に扱う。必要なWebhookを復帰し、ブラウザ受入と最終金融確認の後にALBを解除する。

工程9は既存の操作を順番に実施する。12月8日は12月4日の `helpers()`・`extract()` と同じ `update_environment_list()`・`create_runtime()` を再利用し、transportに固定Source・Imageを渡した。Human専用のAPI作成入口がroot・TTY、GO／Drain／lockのHuman確認、固定入力、排他的作成マーカーを検査し、未起動の作成までを担当する。次に旧APIを停止・退避し、新APIを起動してHealthを確認する。対象StorefrontはStage済みreleaseにcurrentリンクを置換し既存serviceを再起動する。ENV変更なしは空の置換で既存の保護ENV・Mount・Network・起動条件を維持する。変更時は承認済み項目だけHuman管理で更新する。旧コンテナ・Image・Storefront release・Consumer設定原本を保全する。Health異常時は既存の切戻し経路を使い、Migration後はDB互換性を先に確認する。Migrationなしは専用実行器・Runner・Reader・Snapshotを使わない。

Workerは停止前の実測からAPI実ID・名前・Image・SourceとImage・独立サービスの参照方式を記録する。12月8日の切替では決済・景品自動交換・予約公開・バナーの既存Timerと会員ランクWorkerの自然実行を確認した。反映完了後に追加されたLINE一斉配信・個別返信の共有Timerは、次回API切替で `v2:line:resolve-deliveries` と `v2:line:work-delivery-batches` の両方が同じ新API実コンテナIDを参照することを確認する。送信中・有効Lease・外部結果不明はDrainし、予約やOutboxを削除・再送しない。自動通知Worker・通知4種は現行OFFを維持する。対象数・ID・有効状態は最新Handoffと実測で決める。busy skipは完了証跡に含めない。公開再開の安全条件が成立している場合、次回の自然実行正常終了は工程11で確認する。

## 3. パターンと省略条件

全パターンで工程1～5のScope・Authority・正式Artifact・非稼働Stage・一括GO、工程9の対象Health、工程11を適用する。Stageは同一性が有効なら既存証跡を使う。互換性と既存切替経路から無停止と判断できる場合はALB操作を省略する。停止が必要なら工程5・10でHumanが切替・解除する。DB変更を伴わないときは新規SnapshotとMigrationを省略できる。現行Release Gateのbackup／restore証跡は維持する。

| パターン | 切替・確認対象 | Drain・Fenceと受入 |
|---|---|---|
| API-only、Migrationなし | APIだけ切替、該当API・依存Health | Writer・金融処理に影響するときだけ工程6。画面影響があれば工程10 |
| Admin-only | Adminだけ切替、Admin Health | API契約が互換ならDB工程・Writer停止を省略。Humanが対象Admin画面を確認 |
| Storefront-only | 承認済みSiteのBuildとAPI契約を照合しStorefrontだけ切替 | 互換ならDB工程・Writer停止を省略。Humanが対象Storefrontを確認 |
| Migrationなしの複数サービス | 依存順に対象だけ切替・Health | 影響するWriterだけDrain。対象画面を確認 |
| Migrationありの一括反映 | 工程1～11。単一サービスでもMigrationがあれば同じDB条件 | 金融Drain・全該当Writer Fence、Snapshot available、前後照合が必須 |
| Worker／Timerのみ | 変更対象の起動抑止・Drain・切替・復帰、次回起動状態を確認 | 外部送信の結果不明時はHOLD。DB変更・画面影響・流入遮断がなければ工程7・8・10を省略 |

## 4. Migration専用経路と機密境界

一括GOは対象Site、Release、正式Source／Tree、Image digest、MigrationファイルごとのSHA256・順序、期待する前後Ledgerと検査項目に結び付ける。実行直前に限定経路内でImage内のファイルと固定値、実DBのLedger・必要Schema・データ整合性、SnapshotとFenceの有効性を照合する。単一起動に限定し、各ファイルの成功を確認して次へ進む。適用後も同じ検査項目を照合する。MigrationごとのGO・Human入力は不要。

既存DB接続情報・サービス固有ENVは実行環境内だけで利用する。Codexによる秘密値・接続情報の取得、閲覧、表示、コピー、記録は禁止。任意SQL・任意コマンド、汎用root、Docker制御、全ENV参照、全件migrate、Ledger書換え、自動rollbackを許可しない。結果出力は工程、対象ファイル識別子、結果区分、許可リストのエラー種別・SQLSTATE、合否と必要な集計だけ。生ログ、例外本文、SQL・パラメータ、会員情報を返さない。

異常時は後続処理を止め、試行記録とFenceを保持する。状態不明・一部適用時は限定照会でLedgerと事後条件を照合し、確定済み工程を再実行しない。復旧判断が必要ならHumanへ引き継ぐ。Snapshotは外部決済・送信を復元しない。DB Restoreと隔離Restore Testの要否は既存Gateと当該ReleaseのHuman判断に従う。

## 5. 共通実行器の採用条件

正式Artifactの発行・検証は既存の[Platform ARM64経路](platform-production-arm64-runtime.md)と承認済みSite側経路を使う。11月25日のOne-shotは適用実績があるが、Creator／Readerの内部例外とHuman専用起動があった。成功したStage・切替・One-shotの操作を再利用する。Codex専用入口の配備・権限は本改訂では付与しない。

最小実装案は、既存One-shotを呼ぶ固定の入口と結果照会をRepositoryで版管理すること。ホスト側の信頼済み設定が承認済みReleaseとdigestを解決し、呼出者にはそのReleaseの実行・状態照会だけを許可する。呼出者がImage、ファイルパス、ENV、SQL、引数、実行器や承認情報を差し替えられないようにする。同時・重複起動を排除し、開始記録を永続化して切断後も状態を照会できるようにする。既存のStage・Health経路は維持する。

別GOで実装したら、OLD Test専用のDB・ENVと合成データで、同じ実行器版・呼出権限・実際の起動／照会経路を通す。正常系はStageからDrain、Fence、Snapshot条件、順次適用、Ledger・Schema・整合性、復帰まで確認。異常系はアイドルポーリング・PID交代、処理中Writer、誤digest・順序、Snapshot不足、二重起動、Creator／Reader例外、途中切断を再現し、拒否・安全な診断・再適用防止を確認する。模擬秘密値が出力に現れないことも確認する。結果を版・入力・権限条件に紐付け、NEWへの限定配備・適合確認まで停止前に済ませる。

リリースごとに変えるのはScope・Authority・Artifact・Migration・ENV対象キー・運用条件・個別承認だけ。実行器本体・権限境界・基本順序を都度変更せず、専用Creator／Reader／Starter／Observer／Validatorを原則新設しない。メンテナンス中の開発・再封印は原則禁止。実障害は安全に停止・復旧し、修正を要する版は別途OLD Testで検証する。

### 限定Migration入口のSourceと実証

工程8の共通入口は [production-migrations](../../../scripts/ops/production-migrations) の `run RELEASE_ID`、`status RELEASE_ID`、明示復旧用の `resume RELEASE_ID`。Stage・切替・復帰は上表の既存経路で行い、Migrationなしの場合はこの入口を使わない。配備時は呼出者にこの入口だけを許可し、実行ファイル、Python、設定、証跡DB、ホストアダプターとその依存物は呼出者が変更できない所有・権限にする。呼出者にENV指定、インタープリター、Dockerソケット、DB接続を渡さない。

- Stage発行元がPlatformおよび対象Storefrontの非稼働Stage結果を実測・検証し、その原本SHA256（`stage_receipts`）を固定計画に記録する。計画からSource・Tree・Authority、Artifact・Image・Build、対象サービス、運用条件とアダプターのSHA256、順序付きMigration名・SHA256・前後Ledger件数とdigestを解決する。Ledgerは順序付きMigration名（拡張子なし）のUTF-8 JSON配列を空白なしで符号化し、SHA256を取る。
- 共通制御と私有の `ordinary_go.authorized()` は、登録済み発行元の現行GOについて、Site・Release・scope・Stage原本digest、承認結果・承認者・記録参照・承認時刻を照合する。期限なしで承認された新規記録は既存の `expires` 項目を null とする。旧期限付きGOを無期限へ読み替えない。
- 同じ保護済み `evidence-sources.json` に、Release専用の `cutover_complete`（既存の反映全体の完了原本）と `go_stop`（Human取消または中止）を登録する。両方ともSite・Release・Stage原本SHA-256・GO原本の全バイトのSHA-256に対応付ける。既存の完了記録を発行するときに結合項目を含め、別の完了票は作らない。取消・中止は承認管理側がHuman決定参照と理由を既存の排他的作成処理で一度だけ保護記録にする。呼出者による発行・変更・削除を許可しない。承認原本と終了記録は同じReleaseの再開可能期間を通じて保全する。
- Creator・Starterは不可逆操作の直前に同じGOと終了状態を照合する。Migrationを含む反映ではRuntime切替・Worker復帰にも同じ検査を適用する。登録不備・信頼できない親ディレクトリ・結合不一致・終了済みはHOLD。既存JournalのMigration PASSは適用済み工程の再実行を防ぎ、反映全体のGOは終了させない。送信済み要求の結果不明は保全し、取消後の新規起動・無条件再送は行わない。
- GO後に取得したSnapshotは別の証跡に記録する。承認済みStageのdigestを維持し、Humanが確認した対象DB、ReaderのDB実測、元のfreeze時刻・digest、Snapshotのavailable状態を照合する。
- 固定アダプターとのやり取りはホスト内のJSON標準入力／出力に限る。[共通制御Source](../../../scripts/ops/production_migrations.py) の `Host.call` と `verify_reader` が入出力仕様である。アダプターは各呼出しでRelease・plan digest・phase・index・nonceを照合して応答に結合する。`fence` は最新の金融Drain、対象DB、連続Fenceと同じSnapshotがavailableである証跡を取得する。`create` はこのFenceを再確認し、成功版Creatorの固定Image・設定照合と未起動Runner作成を行う。既存Runnerとの衝突・作成状態不明なら停止する。
- `pre`／`post` は修正版Readerの作成・起動・終了とObserverによる読取り専用トランザクションのrollback、Image内ファイルのhash、Ledger・Schema・履歴・金融検査を含む。`start` はStarterの責任で**起動直前**に同じGO・Fence・Snapshot、pre receiptのhashと鮮度、実測RunnerのID・Image・revision・コマンド・Mount・未起動状態を再照合し、排他的intent後に1件だけ起動する。postは同じRunnerの単一起動・終了0とpreへの結合を証明する。生ログ、ENV、照会結果はアダプター内部に留める。運用条件packと私有ヘルパーの同一性をアダプター側でも検証する。
- [共通ホストアダプター](../../../scripts/ops/production_migration_adapter.py) が、固定した計画・順序・実測値・receiptの照合を担当する。ホスト専用の `conditions.json` は対象DB・architecture、封印済み私有接続Sourceと固定読取りpackのSHA256を持つ。NEW担当は以下の接続を私有原本に実装する。既存Human専用入口の認可とTTY検査を維持し、新しい非対話入口では元と同じ最終送信時の照合を行う。

| NEW担当が接続する処理 | 成功版からの再利用と受入条件 |
|---|---|
| `writer_proof`、`inspection_hashes`、`measure`、`image`、`runner`、`runner_template`、`check_parity` | pre/postで実DB・金融・Writer・Snapshotを照合する。起動直前は既存のwriter_proofでWriterの連続停止・再起動抑止と同じSnapshotを確認し、固定Imageの読取り専用コンテナでMigrationファイルhashを再照合する。両処理はDB接続を使わない。 |
| `create_runners`、`created_set` | 成功版Creatorが衝突チェック後、作成前に排他的latchを実行する。latchが返すintent digestと順序付きID全体を保護記録に保存する。 |
| `reader_spec`、`read`、`evaluate`、`inspect_read` | pre/postは成功版のReader・Observer・検査を通す。明示復旧時のinspectは実行停止と要求終端を確認してから固定照会とrollbackを行う。 |
| `start_runner` | 成功版Starterのpre検証と実体再照合の後にlatchを実行する。固定IDへの送信直前にbefore_sendでGO、元Fence・Snapshot、pre鮮度とintentを再確認する。開始受付後はpostで完了を確定する。 |
| `runner_history`、`effect_history` | 他の起動経路を排除し、元IDの実測起動履歴を確認する。Release全体のCreator・Starter・Readerの発行前intentを、同じdigestの終端証跡（完了または確定拒否）と突合する。履歴の欠落、遅延発効の可能性、終端未確認はUNKNOWN。 |

- 通常の `status RELEASE_ID` はローカルJournalのphase・index・post確定件数を返す。DB・Fence・Reader照会を起動しない。Docker状態で終了0を確認してpostを取得する。詳細照合は排他下の明示resumeで行う。応答待ちの上限は実行300秒、復旧照会は同じ封印版で実測した `recovery_read_budget_ms`（最大300秒）。タイムアウトでRunnerやDBを停止しない。
- 復旧は同じReleaseの `resume RELEASE_ID` で明示する。`run` の再呼出しは既存記録を返す。排他ロックを実行アダプターにも継承し、前の呼出しが残る間は復旧を開始しない。NEW担当は私有原本からCreatorの設定照合、Reader・Observerの固定読取りと判定、実起動履歴、未処理要求の照合を接続する。OLD担当は共通制御・アダプター・判定契約を管理する。アダプターは非同期依頼の行方、Runner ID、元の連続Fence・Snapshotと最新のDB実測を照合する。RestartCountやintentの有無だけからsettledを確定することは禁止する。`settled` は先行する作成・起動要求が後から発効しないことまで確認できた場合だけ真とする。

| 未確定ファイルの照会結果 | 正式な復旧経路 |
|---|---|
| NOT_STARTED（未実行） | 同じRunnerの実起動0、前Ledger・Schema・整合性を照合する。起動intentがある場合は、全試行が確定拒否で、送信直前の永続記録が存在しない場合だけ再開する。拒否記録は保持する。Creatorの結果不明時は元の完全なRunner集合を照合し、作成・起動intentも保留要求も皆無の場合だけ作成できる。 |
| RUNNING（実行中） | Fenceを保持しDocker状態で終了を待ち、後で明示resumeする。再起動・強制終了はしない。 |
| APPLIED（適用済み） | 保存したpreに対応する同じRunnerの単一起動・終了0、実ファイル、後Ledger・Schema・履歴・金融整合性を含む新鮮なpost証跡が揃った場合のみ、resumeでpostを追記して次の未確定ファイルへ進む。 |
| UNKNOWN（不明・失敗・照合不能） | 同じ試行とFenceを保全してHOLD。終了表示単独・部分適用・元証跡不足はこの区分。限定照会で解消できなければHumanの個別復旧判断へ引き継ぐ。 |

resumeは有効なGO・同じplanとアダプターを再照合し、従来のINTENT／HOLD・理由・復旧判断を追記してから進む。以前のpre／postは保持する。証跡DBの削除、状態の強制書換え、別Release IDによる回避を禁止する。

OLD Test実証は別GOで、通常のoldtest-deployから独立した専用DB・合成データ・試験用権限で行う。実証対象はこのPRの固定HEAD／Tree、入口・共通制御・共通ホストアダプターのSHA256、対応する非公開計測Source・条件と照会packのSHA256を一組で封印する。専用呼出者で同じ `run`／`status`／`resume` を使用し、§5の正常・異常系、並行起動・切断後の再呼出し、呼出者からの設定変更拒否・秘密値非出力まで確認する。資料中の伏せ字版を実行せず、ホスト側の接続と実証の完了をStage前に記録する。

## 6. 指示・引継ぎ・完了報告

指示形式は「Release ID／Runbook版／工程番号・担当／対象と固定入力・既存証跡／工程表の標準指示／完了・HOLD条件／次の適用工程」。担当交代時にも同じ形式を使い、チャット独自のGate・追加GO・全件再テスト・再Build・再Stage・順序変更を加えない。

既存Handoffに次を記録する。公開記録は公開可能な識別子と集計に限り、非公開の運用詳細は既存の限定保管先に置く。

```text
Release ID / Runbook版 / 適用パターン / 現在・次の工程 / 担当
Platform・SiteのSource / Tree / Workflow Authority / Contract
Artifact ID / Image digest / Build ID / 実行器版・OLD Test証跡
更新・据置サービス / Worker・Timerの元状態と復帰状態 / Feature ON・OFF
ENV変更キー名のみ / 運用条件 / 個別承認の対象・期限
Migration NONE または順序付きファイル・SHA256・期待／実測Ledger・検査結果
ALB / Drain・Fence / Snapshot available / 一括GOの範囲と証跡
各工程番号 / PASS・HOLD・未実施・適用外と理由 / 実施者・時刻・証跡
最終稼働版・Health / Human受入・流入復帰 / 所要時間 / 復旧資産・残課題・次の操作
```

標準からの逸脱は理由・必要性・影響範囲、代替手順、Human承認と有効範囲をHandoffに明記する。恒久変更は別途Human決定と本書の改訂を要する。11月25日のPaidy残存5件の個別判断とSecurity限定受容は当該Release限り。過去のGO、例外、SourceやSnapshot識別子を次回に転用しない。Schema適用後の機能単体有効化でMigrationを省略した実績は、初回機能反映の省略根拠にしない。
