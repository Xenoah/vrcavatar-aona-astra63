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
