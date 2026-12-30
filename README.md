# Aona ｜ PC 通常版 v1.1.0-alpha.2

成人女性のオリジナルキャラクター Aona を、正式版 [v1.0.0](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.0.0) のリグと設定を土台に再設計しました。青い髪と本人から見て右のサイドポニー、深いティールのシャツ、白衣が標準の姿です。

![Unity での指差しと正面・側面・背面](Preview/Aona-Unity-views.png)

## 最初に確認すること

1. [プレリリース](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.1.0-alpha.2) の PC 用 ZIP を新しい場所で展開し、末尾のフォルダー名を `vrcavatar_aona_astra63` のままにします。既存プロジェクトと分けてください。Git での取得方法は下記の「再生成」にあります。
2. VRChat Creator Companion の Add Existing Project で追加し、Manage Project で VPM 依存関係を復元します。対象は Windows 64bit、Unity 2022.3.22f1、Avatars / Base 3.10.2 です。SDK そのものは含みません。
3. `Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity` を開きます。モデル名は Xenoah。FX、2ページの表情メニュー、15口形、視線、髪の PhysBone を引き継いでいます。登録 ID は空です。
4. `Tools → Aona Motion QA → Run pose and facial checks (local)` から検査し、`Logs/Aona-Motion-QA-v2/result.txt` の末尾を確認します。プレビューの撮影と SDK のローカルビルドは [Unity の再検証手順](Rebuild/Unity-JA.md) にまとめました。

## alpha.2 の見どころ

[手指と表情の9秒動画](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/download/v1.1.0-alpha.2/Aona-Unity-motion.mp4) は Unity Editor で口形を時間指定した無音のプレビューです。

- ポニーテールの結び目を約45 mm 後ろ、約42 mm 中心寄りに移動しました。青い毛束の正面での張り出しは約99 mm から30 mm になりました。髪の6本のボーンも同じ角度で移しています。
- 左右それぞれ48辺で白衣の身頃と袖をつなぎ、肘のウェイトを広げ、ステッチと折り返しを袖口の生地と一体にしました。握り込むときの親指の先を最大3.5 mm 補正しました。
- 上まつげがまぶたの途中で消える箇所を減らし、涙を頬の表面に沿わせました。比較画像は上が alpha.1、下が alpha.2 です。
- 顔に開口部を作り、頬、口角、唇、口腔壁、歯茎、上下の歯列、舌根と舌先まで同じメッシュでつないでいます。発話は Face のシェイプキーで変形します。口形の切り替えに画像の差し替えは使いません。

![ポニーテールの正面・側面・背面を上下で比較](Preview/Aona-Unity-ponytail.png)
![半まばたき・涙・肩の比較](Preview/Aona-Unity-comparison.png)
![笑顔と口腔の正中断面。断面だけは構造を見分けるため色分けしています](Preview/Aona-mouth.png)

## 原画からの改修

原作者によるフルスクラッチの Aona の原画を参照し、正面・側面・背面 T ポーズを設計しました。横顔の奥行き、後頭部、白衣背面は正面寄りの一枚絵から補った形です。Blender 上で顔、虹彩、口、前髪と束ごとのポニー、胴、脚、衣装を再構築しました。v1.0.0 の手の形状・指ウェイトを移し、71ボーンの階層を維持して肩、眼球、髪などの位置を合わせました。

- シャツの基準色は sRGB `#176B65`。襟、前立て、ボタン、白衣のラペル、左右のパッチポケット、袖口、折り返した裾を造形しました。
- ストレートパンツの折れと縫い目、ポケット口、ベルトループ、金具、靴の甲とソールの縫製を追加しました。専用の Aona/Ink シェーダーが色面、影と輪郭線を描きます。
- 頭頂からの位置を全高で正規化した場合、原画に対するモデルの差は、あご −0.51、瞳 −0.56、ベルト中央 +0.74、白衣裾 −0.14、パンツ裾 +0.73 ポイント。原画側は手計測、モデル側は静止時のメッシュ、眼球ボーンとバックル設計値です。原画のポーズと投影の違いを含みます。[計測結果](Preview/landmarks.json) と [指差しレンダー](Preview/Aona-comparison.png) を参照してください。

![襟、ポケットとウエスト、靴の詳細](Preview/Aona-Unity-tailoring.png)

## PC 版の確認結果

| 検査 | 結果 |
| --- | --- |
| [SDK の負荷判定](Preview/performance.txt) | 総合 Medium。68,754三角形は Good、スキンメッシュ4個が Medium。マテリアルは共通1個、4スロット。PhysBone は1個、対象6本、コライダー0個 |
| [Unity](Preview/verification.txt) | 47,104頂点、71ボーン。Humanoid 53ボーン、12表情、15口形、まばたき、視線、手指30関節、四肢、姿勢復帰を確認。禁止コンポーネント0件 |
| [ウェイト](Preview/finger-influences.csv) | 各指関節の影響頂点数は最小48。重みの和の最大誤差 1.20×10⁻⁷ 未満 |
| [手と口の連続動作](Preview/gestures.txt) | 左右各8種、24 fps で216フレーム。異なる指の交差検出0。停止中のずれと中立復帰誤差は測定精度内で0。唇中央の開きは SIL 0.68 mm、PP 0.50 mm、aa 27.36 mm |
| [口腔](Preview/oral.json) | 無表情、単独の表情・口形、表情と口形の重ね合わせ、隣接する口形間の25%、50%、75%を含む計793通り。口周辺の非隣接三角形の交差0、頭部本体の不整合辺0 |
| [髪](Preview/pony.json) | 基準姿勢と32姿勢でポニーの毛先と顔、ポニー全体と体・白衣の交差0。白衣との標本最小距離58.36 mm。Unity で根元を8°回して復帰を確認 |
| [衣服](Preview/motion.json) | 200姿勢で Body と Coat の交差、袖と身頃の非隣接面の交差、袖の自己交差、退化三角形は0件。前身頃の標本最小間隔11.15 mm。シャツ本体と白衣身頃の計5,376面はすべて四角形 |
| SDK 3.10.2 | Windows ローカルビルドに成功（2,031,182 バイト）。テスト用シーンと新規アップロード用シーンで未登録を確認。別の一時シーンで Build & Test が成功 |

[手指の一覧](Preview/Hands.png)・[15口形](Preview/Speech.png)・[表情と発話](Preview/Expressions.png)・[フレーム別測定](Preview/gestures.csv)・[腕を下ろした姿勢](Preview/Unity-lowered.png)

200姿勢の内訳は歩行56、走行48、腕上げ32、肘の屈伸30、体幹30、その他4です。[alpha.1 に同じ検査を適用した結果](Preview/motion-alpha1.json) と比較すると、1姿勢での袖・身頃の非隣接三角形ペアは最大542組から0組、袖の主生地の自己交差は最大230組から0組に減りました。改修後の未分類の検出は最大13組で、すべて接合部の共有頂点です。肘付近の三角形の最小面積は基準姿勢の1.63%から7.96%になりました。

### 口形とジェスチャーの再生

SDK 3.10.2 では `Face` 1個に15口形を割り当てています。[各口形の移動量](Preview/visemes.csv) で SIL にも1,817頂点の変化があることを確認できます。[笑顔を保持した SIL → aa → SIL](Preview/visemes.txt) では、下の歯を含む歯列は最大8.406 mm、舌は7.338 mm、口腔内壁は5.824 mm 動きました。最後の SIL、笑顔、中立姿勢への復帰誤差は表示精度内で0でした。

LocalTest を開き、`Tools → Aona Motion QA → Check gestures and speech (local)` を実行します。SDK の標準クリップから読み取った左右の手の動き、発話、表情、視線とまばたきを再生します。検査画像と測定値は `Proof/gestures` に出力されます。動画を再生成するには、libass 対応の FFmpeg を使い、そのフォルダーで次を実行します。

```powershell
ffmpeg -framerate 24 -i 'frames/pose_%04d.jpg' -vf 'pad=1152:512:0:52:color=0x172E48,ass=labels.ass' -frames:v 216 -c:v libx264 -crf 16 -pix_fmt yuv420p -movflags +faststart -an Aona-Unity-motion.mp4
```

## 確認範囲

ウェイトの検査は Unity でポーズを適用した状態、布と口腔の交差検査は Blender の標本姿勢です。指の付け根の水かき、同一平面での接触、連続衝突、すべての組み合わせは対象外です。髪同士は束を重ねています。角度によって襟付近の細い輪郭と目尻の線が残り、深く曲げた肘の内側は縮みます。

VRChat クライアントでの試着、実際の音声入力、PhysBone の揺れ方、HMD、アナログ指入力、Quest、他者との同期は未検証です。VRChat へのアップロードは行っていません。[ローカルテストと新規アップロードの手順](Rebuild/Unity-JA.md) を分けて記載しています。

![表情クリップ12種](Preview/Aona-Unity-faces.png)

## Blender での再生成

通常利用には同梱の FBX とアトラスを使えます。再生成用には Git と Blender 5.1 を用意し、タグ v1.0.0 が取得できるクローンで実行します。ZIP だけの場合は Git 履歴がないため、以下のクローンから始めます。

```powershell
git clone --branch v1.1.0-alpha.2 https://github.com/Xenoah/vrcavatar-aona-astra63.git vrcavatar_aona_astra63
Set-Location vrcavatar_aona_astra63
git fetch origin tag v1.0.0
blender --background --factory-startup --python-exit-code 1 --python Rebuild/main.py -- --render
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/landmarks.py
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/motion.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_oral.py -- --sweep
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_pony.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/mouth_views.py
```

`Proof` に編集用 Aona.blend、Xenoah.fbx、Xenoah_Atlas.png、レンダーと検査出力を生成します。Unity で再取り込みする場合は生成した FBX とアトラスだけを各既存ファイルへコピーし、.meta の GUID を維持してください。

## 収録範囲

通常版のアバター、オリジナルの描画・生成・検証コード、着衣のプレビューを収録。原画ファイル、外部物理モデルとその検証データ、SDK、ビルド済みアバター、登録 ID、ローカル環境のログは配布に含めていません。依存製品の利用条件は各提供元の規定に従ってください。安定版は main、開発版の統合は develop、個別の変更は feature ブランチで管理します。
