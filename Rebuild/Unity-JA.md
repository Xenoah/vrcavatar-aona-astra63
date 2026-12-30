# Unity で Aona を確認する

対象は通常版 v1.0.0 から分けた Windows PC 用の作業コピーです。Unity 2022.3.22f1 と VRChat Avatars / Base 3.10.2 を使います。SDK は同梱しません。依存パッケージを VCC で復元してから作業してください。

## 通常の確認

1. `Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity` を開きます。アバター名は v1.0.0 と同じ Xenoah です。Prefab の FX、表情メニュー 2 ページ、口形、視線、ポニーテールの PhysBone を使用します。
2. `Tools → Aona Motion QA → Run pose and facial checks (local)` を選びます。既存の検査は Prefab に対して視線 4 方向、まばたき、15 口形、12 表情のクリップ、胴体と四肢、手指 30 関節を動かし、中立姿勢に戻せるかを検査します。`Logs/Aona-Motion-QA-v2/result.txt` の末尾で PASS を確認し、同じ場所の画像も確認します。

## FBX を更新したとき

専用コピーの Unity を閉じ、プロジェクト直下で PowerShell から次を実行します。Unity.exe の場所はインストール先を入力します。

```powershell
$editor = Read-Host 'Unity.exe path'
if (!(Test-Path -LiteralPath $editor -PathType Leaf)) { throw 'Unity.exe not found' }
New-Item -ItemType Directory -Force -Path Proof\unity | Out-Null
$run = Start-Process -FilePath $editor -WindowStyle Hidden -ArgumentList @(
    '-batchmode', '-projectPath', ('"' + $PWD.Path + '"'),
    '-logFile', 'Proof\unity\verify.log',
    '-executeMethod', 'AonaReferenceQA.Verify', '-quit'
) -Wait -PassThru
if ($run.ExitCode -ne 0) { throw 'Unity verification failed' }
Get-Content Proof\unity\verification.txt
```

`Verify` は FBX の新しい基準姿勢とボーン参照順、視点、まばたき、マテリアルを既存の Prefab とインポート設定へ同期します。指は元の Humanoid の補正角を保ちます。再現のため、FBX、アトラス、モデルの .meta、Prefab は一組で扱ってください。Verify では対象シーンの保存や表情メニューの作り直しは行いません。

`Proof/unity` にカメラ画像、メッシュ統計、ウェイト合計の最大誤差、バインド姿勢の残差、各指ボーンの影響頂点数と従来の検査結果を出力します。数値の検査に加えて指先や襟などの局所的な重なりを目視してください。

- `Aona-Unity-views.png` は指差しと T ポーズの正面・側面・背面を同じ縮尺で撮影しています。
- `Aona-Unity-tailoring.png` は襟と前立て、ベルトとポケット、靴とパンツの裾の拡大です。
- `Aona-Unity-faces.png` は既存 FX の 12 クリップを番号順に各段左から右へ 4 列で並べています。
- `Unity-lowered.png` と `Unity-lowered-quarter.png` は上腕を鉛直から 6 度開き、前腕を約 14 度前に傾けたときの袖と腰の目視検査用です。

画像は LocalTest のカメラを一時的に正投影に切り替え、同じマテリアルで描画しています。ポーズと表情は同一フレーム内で古いスキニング結果が再利用されるのを避けるため、各ポーズの変形後のメッシュを BakeMesh で取得して描画します。画面は Unity Editor の検査画像です。

## SDK ローカルビルド

`Verify` の成功後にだけ実行します。登録 ID が空の LocalTest を対象に SDK の `IVRCSdkAvatarBuilderApi.Build` を呼びます。非同期処理の終了を待つため、ここでは `-quit` を渡しません。

```powershell
$build = Start-Process -FilePath $editor -WindowStyle Hidden -ArgumentList @(
    '-batchmode', '-projectPath', ('"' + $PWD.Path + '"'),
    '-logFile', 'Proof\unity\sdk.log',
    '-executeMethod', 'AonaReferenceQA.BuildLocal'
) -Wait -PassThru
if ($build.ExitCode -ne 0) { throw 'Local SDK build failed' }
Get-Content Proof\unity\verification.txt -Tail 1
```

成功時は `SDK LOCAL BUILD PASS` とバイト数を記録し、ローカルの `Logs/Aona` に出力を保管します。SDK の許可コンポーネント検査とローカルビルドの成功で確認できる範囲には、実機 HMD、VRChat クライアントでの挙動、アップロード審査、ネットワーク同期、任意のワールドでのシェーダー表示は含まれません。SDK がシーンの間接光キャッシュを更新する場合があるので、ビルド後に差分を確認してください。アバターの公開や上書きは実行しません。

## 同一カメラでの差分確認

FBX とアトラスを差し替える前に、上の検証用コマンドのメソッド名を `AonaReferenceQA.CaptureBefore` と `AonaReferenceQA.CapturePonytailBefore` に変更してそれぞれ実行します。LocalTest の目・涙・肩を `Proof/alpha2/before/Aona-details.png` に、髪を `Proof/alpha2/before/Aona-ponytail.png` に保存します。基準画像がすでにあれば、取り違えを防ぐため処理を停止します。

差し替え後に `AonaReferenceQA.VerifyRevision` を実行すると、通常の Verify に続き、同じカメラ位置、正投影の縮尺、ポーズで撮影します。どちらも `-quit` を指定します。比較結果は `Proof/alpha2/Aona-Unity-comparison.png` で、上が改修前、下が改修後です。各段の左から `Blink` 50% を斜め 18 度、`EXP_11_Cry` 100% を正面、指差し時の左肩を斜め 18 度から見ています。各画像は 840 × 680 ピクセルです。

## SDK のローカルテスト

この PC のテスト用アバター一覧に追加するときだけ、上の SDK ローカルビルド用コマンドのメソッド名を `AonaReferenceQA.TestLocal` に変更し、ログは別名にして実行します。`-quit` は指定しません。SDK の `BuildAndTest` はテスト用の一時 ID を発行することがあるため、未登録の LocalTest の複製を一時シーンで処理します。元のシーンや Prefab へ ID を書き戻しません。

`Proof/unity/verification.txt` 末尾の `SDK LOCAL TEST PASS` は、SDK からビルド成功通知を受け、テスト処理が完了し、元の登録 ID が空であることを確認した結果です。VRChat クライアントでの試着、アカウントへのアップロード、他ユーザー側の表示は検査範囲外です。

## PC の負荷とポニーテール

`Verify` は LocalTest のアバターを SDK の `AvatarPerformance.CalculatePerformanceStats` に渡し、PC 用の判定を `Proof/unity/performance.txt` に保存します。総合評価、項目別評価、Skinned Mesh Renderer 数、マテリアルスロット数、共有マテリアルの種類数、PhysBone のコンポーネント数と対象 Transform 数を確認できます。PC の総合評価は SDK の基準に従うもので、描画フレームレートは別に測定する必要があります。評価だけを更新するには `AonaReferenceQA.MeasurePerformance` を指定します。

`Proof/unity/ponytail.csv` は頭からの相対位置とウェイトが 0.001 を超える頂点数です。PhysBone の有効状態、ルート、6 本の親子関係を確認し、根元を 8 度回して髪が変形し、元に戻ることを検査します。物理演算の揺れや整定時間は実機での確認が必要です。

`VerifyRevision` で出力する `Proof/alpha2/Aona-Unity-ponytail.png` は上段が改修前、下段が改修後で、左から正面・側面・背面です。

## 手動で Build & Test する場合

1. `Xenoah_LocalTest.unity` を開き、対象が Xenoah だけであることと Pipeline Manager の Blueprint ID が空であることを確認します。SDK がテスト ID を付けるため、シーンをプロジェクト内の別名で保存した作業用コピーを使います。
2. Windows 向けの設定で `VRChat SDK → Show Control Panel → Builder` を開き、対象アバターを選択します。エラーを解消して `Build & Test` を実行します。ログインを求められた場合は自分で行います。
3. PC 版 VRChat のアバター一覧でローカルのテスト用アバターを選び、鏡の前でまばたき、泣き顔、ジェスチャー、肩上げ、歩行と走行、振り向いた後の髪を確認します。テスト用コピーやテスト ID を配布ファイルへ戻さないでください。

## 新規アップロードを本人が行う場合

アップロードは上記テストとは別の手動操作です。配布物の利用条件を確認し、アカウント所有者本人が行います。

1. `Xenoah_UploadReady.unity` を別名で保存し、非公開の作業用コピーを開きます。対象とログイン中のアカウントを確認し、Blueprint ID が空であることを確かめます。既存 ID や更新対象が表示されたら停止してください。既存アバターの上書きは行いません。
2. Builder で新規作成の対象、PC プラットフォーム、名前とサムネイルを確認します。最初は `Private` を選び、警告と利用条件を読んだうえで、本人が新規アップロードの操作を確定します。
3. 完了後は作業用コピーを非公開で保管します。割り当てられた ID、認証情報、SDK 本体、ログ、生成バンドルを Git や配布 ZIP に入れないでください。

## 口形と口内の検証

ローカル検証用のメソッド名を `AonaVisemeQA.Check` にして `-quit` 付きで実行します。LocalTest の複製をメモリ上だけで開きます。SDK のビルドやテスト登録は行いません。

* Avatar Descriptor が参照する口形用のレンダラーは、有効な `Face` 1 個です。`Proof/unity/visemes.csv` で割り当て順と全 15 口形の変位を確認できます。各行は口形 1 個を 100% にして計測した結果です。`delta_vertices` はインポートしたシェイプの変位ベクトルがゼロでない頂点数、`baked_moved` は中立姿勢から 0.001 mm を超えて動いた頂点数、`max_mm` は最大移動距離です。全身の検証に使う `motion.txt` の計数基準は 0.05 mm 超なので、同じ形状でも計数結果は異なります。
* `Proof/unity/visemes.txt` では笑顔を 100% に保ち、無音 → aa → 無音の切り替え後に、無音・笑顔・中立姿勢へ戻るときの誤差を確認します。発話中のマイク入力やクライアントでの音声解析は含みません。
* 領域ごとの計測には、アトラス上の歯、舌の先端側、口内壁の手前、唇の内側に割り当てた色を使います。唇と接する折り返しのほか、同じ色を共有する舌根と奥の壁をサンプルから除きます。頂点数は Unity が UV 境界などで分割した後の値です。配色を変えた場合は `ReadRegions` の色も更新してください。

## Standard v1.0.2-alpha.2 の比較

旧 v1.1.0-alpha.1 のモデルを使って比較用の画像を保存した場合だけ、VerifyRevision で過去のポニーテールと目元・肩の上下比較ができます。右横・斜め・左横の耳は Proof/unity/Aona-Unity-ears.png に出力します。通常の検査は Verify、AonaVisemeQA.Check、AonaGestureQA.Batch、BuildLocal を別々に実行します。TestLocal の表示名は Aona Standard 1.0.2 です。SDK のテスト登録成功と実クライアントの表示確認は別の項目です。

## 目の追視・閉眼テスト

LocalTest のシーンとプレハブを使用します。上の Verify と同じ Unity バッチコマンドの実行メソッドを `AonaEyeQA.Check` に、ログ名を eyes.log に変えて実行します。描画に GPU が必要です。Proof/eyes に正面・側面、斜めと半閉眼、ウィンク、表情のシート5枚と eyes.txt、unity-eyes.csv が作られます。表情は各クリップの中央時刻で Face のカーブを評価します。Unity の投影結果と Blender の交差検査は異なる指標です。

## 髪と脚の検査

旧版は Git タグ v1.0.2-alpha.1 を別の場所に展開し、旧版に現在の AonaHairQA.cs と同名の .meta をコピーしてから AonaHairQA.CaptureBefore を実行します。出力された Proof/hair102 の末尾が -before.png の2枚を現行版の同じ場所にコピーします。旧版で生成した Proof/Aona.blend は現行版の Proof/hair102/before.blend に置きます。

現行版で AonaHairQA.Check と AonaHairQA.Frames を、Verify と同様に別々の Unity バッチで実行します。髪の比較シートと髪の動きの連番が Proof/hair102 に出力されます。脚は AonaReferenceQA.Verify の Humanoid first-child PASS で左右とも2箇所のインデックスが0であることを確認します。

Blender で Rebuild/check_hair.py を実行すると hair.json を出力します。末尾に -- --before を付けると旧モデルを同じ方法で検査し hair-before.json に出力します。
