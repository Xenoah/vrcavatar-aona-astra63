# Aona ｜ PC Standard v1.0.4-alpha.1

成人女性のオリジナルキャラクター Aona を、正式版 [v1.0.0](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.0.0) のリグと設定を土台に再設計しました。青い髪と本人から見て右のサイドポニー、深いティールのシャツ、白衣が標準の姿です。

![Unity での指差しと正面・側面・背面](Preview/Aona-Unity-views.png)

## 最初に確認すること

1. [プレリリース](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.0.4-alpha.1) の PC 用 ZIP を新しい場所で展開し、末尾のフォルダー名を `vrcavatar_aona_astra63` のままにします。既存プロジェクトと分けてください。Git での取得方法は下記の「再生成」にあります。
2. VRChat Creator Companion の Add Existing Project で追加し、Manage Project で VPM 依存関係を復元します。対象は Windows 64bit、Unity 2022.3.22f1、Avatars / Base 3.10.2 です。SDK そのものは含みません。
3. `Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity` を開きます。モデル名は Xenoah。FX、2ページの表情メニュー、15口形、視線、髪の PhysBone を引き継いでいます。登録 ID は空です。
4. `Tools → Aona Motion QA → Run pose and facial checks (local)` から検査し、`Logs/Aona-Motion-QA-v2/result.txt` の末尾を確認します。プレビューの撮影と SDK のローカルビルドは [Unity の再検証手順](Rebuild/Unity-JA.md) にまとめました。

## 白衣の裾の揺れ

[Unityでの8秒の比較動画](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/download/v1.0.4-alpha.1/Aona-Unity-Coat.mp4)で、左は脚に追従する通常のスキニング、右は白衣の PhysBone を有効にした状態です。歩行中の右裾、停止直後の折り返し、旋回時の裾の縁に注目してください。カメラは移動に追従し、向きと倍率を固定しました。

![歩行、停止、ジャンプ、旋回、復帰の比較](Preview/Aona-Unity-Coat.png)

左右それぞれ前後の裾に、太ももを親とする既存の2関節を割り当て直しました。静止時の形状とマテリアルは v1.0.3 と同じです。縁の動的ウェイトは最大49%で、上に向かって弱くなります。背面中央の縁取りは左右の動きの境目で折れないように調整しました。SDK 3.10.2 の VRCPhysBone 1.1 を4系統使用します。各関節は6度まで、伸縮・つかみ・ポーズ・対人衝突を無効にしました。脚への追従、角度制限、ウェイトで干渉を抑え、追加のコライダーは使っていません。アバター上で独自のランタイムコードを実行する必要はありません。

### 実測した裾の動き

Unity の Play Mode で移動・旋回・脚の動きを入力し、SDK の物理計算が終わるたびに4系統の回転を60 Hzで記録しました。動画ではその回転を同じアバターに適用し、3フレームごとに描画しています。数値はボーンの先端距離と区別するため、各姿勢で揺れを外したときの白衣と比較して頂点の移動量を測りました。

| 動作 | フレーム | 裾の最大変位 |
| --- | ---: | ---: |
| 歩行 | 150 | 12.83 mm |
| 停止 | 60 | 11.92 mm |
| ジャンプ | 60 | 3.48 mm |
| 105度の旋回 | 90 | 3.76 mm |
| 静止へ復帰 | 120 | 0.27 mm |

全480姿勢で体と白衣の三角形交差、対応する面の反転は0件でした。上部10,583頂点は追加変位0 mm、最終フレームの残留変位は0.001 mm未満です。テストは脚と体幹の入力を制御したもので、歩行クリップそのものやVRChat内の通信・トラッキングは含みません。

- [Play Modeの回転記録](Preview/coat-play.csv)・[ボーン先端の結果](Preview/coat-play.txt)・[白衣頂点の変位](Preview/coat-replay.csv)・[再生時の誤差](Preview/coat-replay.txt)・[交差検査](Preview/coat-replay-check.json)
- [Blenderの4秒動画](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/download/v1.0.4-alpha.1/Aona-Coat.mp4)はボーンに角度を指定して姿勢を比較したものです。[しゃがみ・着座・角度上限など248条件](Preview/coat.json)と[縁取りの負荷試験](Preview/coat-trim.json)で、服の形状と限界付近の変形を確認しました。脚を固定した負荷試験では6度と設定外の7度でそれぞれ256通りを検査しています。
- [再現手順](Rebuild/Unity-JA.md)・[前の安定版 v1.0.3](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.0.3)

## v1.0.3から維持している頭部の形状

左右の横顔から、耳と首の位置に対して後頭部が長く見える点を見直しました。耳より後ろの頭部と髪の土台を別々の割合で詰め、うなじの下縁を丸めました。結び目とポニーの6本のボーンを一緒に約26 mm前へ移動し、各ボーンの長さ、後ろ寄りの結び方、青い髪色を保ちました。

こめかみから耳上へ片側5本の流れを作り、耳の後ろから襟足にかけて片側4本の細い毛束を重ねました。髪の内側に隠れる端と分割数を整理し、髪全体の三角形は17,284から17,326になりました。

![上段がv1.0.2、下段が今回。左側面、右側面、正面、斜め、背面](Preview/Aona-Blender-profile.png)

| [Blenderでの側面計測](Preview/profile.json) | v1.0.2 | 今回 |
| --- | ---: | ---: |
| 鼻先から頭部の後端 | 287.37 mm | 260.93 mm |
| 耳から頭部の後端 | 157.12 mm | 130.68 mm |
| 耳から髪の後端（ポニーを除く） | 205.39 mm | 160.43 mm |
| 鼻先から耳 | 130.25 mm | 130.25 mm |
| 耳の真上で毛が覆う割合（左／右） | 16.2%／16.2% | 70.1%／70.0% |

長さは耳甲介の底を基準とした前後軸への投影値です。耳の上端から1〜26 mm上の幅36 mmの範囲を1 mm間隔で調べ、側面から髪が肌の手前にある割合を数えました。髪の土台と毛束を含む静止時の測定です。頭・首・両眼のボーン端点と、左右の耳と接合部各497点は維持しています。

## 顎先から耳の下まで

顎先の丸みを少し前へ出し、顎の下に厚みを戻しました。下顎角から耳の下へ向かって輪郭を引き上げ、首上部の形と Head・Neck のウェイトを合わせました。口に近いほど補正を小さくし、表情にも同じ範囲で平滑化をかけています。顔の頂点順は変えずに滑らかな法線を再計算しました。

![上段は髪と後頭部の改修後、下段は顎も改修した状態。側面の髪ありと髪なし、正面、斜め、開口笑顔](Preview/Aona-jaw-profile.png)

| [下顎の計測](Preview/jaw.json) | 顎修正前 | 修正後 |
| --- | ---: | ---: |
| 顎先から首前縁までの水平距離 | 40.16 mm | 45.07 mm |
| 顎先から首前縁までの高低差 | 18.22 mm | 14.41 mm |
| 正面の下縁を9断面で測った隣接区間の最大傾斜差 | 15.72° | 10.28° |
| 顎下を2 mm間隔で測った法線の角度差の95パーセンタイル | 5.31° | 4.34° |

[真横](Preview/Aona-jaw-side.png)と[斜め40度](Preview/Aona-jaw-quarter.png)は v1.0.2 と同じ倍率の比較です。照明のある画像と無照明のシルエットを分け、平常・笑顔・aa の輪郭を並べました。首の上端に沿う細い暖色の帯は色分けによるものです。

[口形の2秒動画](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/download/v1.0.3/Aona-jaw-aa.mp4) では、左が v1.0.2、右が v1.0.3 です。上段は髪を隠した真横、下段は髪を表示した斜め45度。Blender で口形 aa を0%から100%にして0%へ戻す動きを24 fpsで描画しました。

表は中立姿勢です。比較元は後頭部と髪を直した段階（4f83601）です。無表情、発音、笑顔、復帰を含む11状態で下顎1,848三角形を調べ、非隣接面の自己交差、法線反転、退化、首中央の接続抜けは0件。額・鼻・目まわり・両耳・唇と口内の比較点は同じ表情で変位0 mmでした。笑顔と aa を同時に100%にすると下唇近くの一部の面積は中立時の約9%まで縮みます。首と顔は別のメッシュで、接続部は重ねています。

![Unityのマテリアルで上段がv1.0.2、下段が今回。正面、斜め、左側面、右側面、背面](Preview/Aona-Unity-profile.png)

[FBXの再読み込み検査](Preview/fbx-roundtrip.json) では、71ボーンの階層と顔の35個のシェイプキーを確認しました。元の Blender モデルとの差はボーン位置で最大0.00036 mm、シェイプキーの頂点で最大0.001322 mmでした。ウェイトの差は小数点以下9桁の精度で0です。

![Unityで同じ照明と向きから見た髪。上段は変更前、下段は変更後](Preview/Aona-Unity-hair.png)
![ポニーテールを左右に振ったときの比較](Preview/Aona-Unity-sway.png)

[ポニーテールの2秒動画](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/download/v1.0.3/Aona-Unity-hair.mp4) は、Unity で6本のボーンに角度を指定し、24 fps で48枚を描画しました。[変位の測定結果](Preview/hair-motion.csv) で48枚の最大変位は54.09 mm、中立に戻したときの誤差は0.00024 mmでした。この動画は v1.0.3 の記録です。ポニーテールの設定は維持しています。実際の PhysBone の挙動はクライアントでの確認が必要です。

[旧版](Preview/hair-before.json) と [今回](Preview/hair.json) は同じ63姿勢で検査しました。髪だけの投影面積を2 mm間隔で測ると、正面は約0.52%増え、側面は約6.17%、真上は約7.43%減りました。顔に正対した90眼と固定カメラから見た36眼で、髪による白目・虹彩・瞳孔の遮りは検出0でした。今回の髪では眉、まつげ、まぶた、耳、口、首、衣装との交差も検出0です。髪の根元は頭皮やこめかみに埋め込んでいます。

左右とも、太ももの先頭の子をすね、すねの先頭の子を足にしました。VRChat SDK で出ていたすねの回転に関する警告の原因を取り除くためです。親子関係と関節位置を保ったまま、Unity の Humanoid から読んだ左右の順番を [検査記録](Preview/verification.txt) に残しました。

## 目の立体構造

原作者の正面・横からのワイヤーフレームを参考に、白目の中央を奥にくぼませました。左右の青い虹彩は前に膨らんだ薄い立体で、瞳孔と光の点も同じ面に組み込んでいます。それぞれ白目から独立した閉じたメッシュです。既存の Face と同じ描画スロットとマテリアルを使います。視線は左右の Eye ボーンで制御し、まぶたは Blink と表情に追従します。一人称視点の高さは瞳の中心、奥行きは v1.0.1 と同じ位置です。

![目の正面、ワイヤーフレームと縦断面。上段が v1.0.1](Preview/Aona-eye-section.png)
![正面、斜め、左右の横顔、追視とまばたき](Preview/Aona-Unity-eyes.png)
![斜め4方向と半閉眼、閉眼](Preview/Aona-Unity-eye-diagonals.png)

- 左右12度・上下8度を維持。Blender の瞳孔の移動量は横5.85〜6.46 mm、縦約4.14 mm。虹彩頂点から白目までの標本最小距離は2.13 mm です。
- [v1.0.1](Preview/eyes-v101.json) と [今回](Preview/eyes.json) を同じ369姿勢・左右738例で検査しました。虹彩とまぶたが交差した例は86から0、白目の外に虹彩が見えた例は171から0。完全に閉じた342例のうち正面・左右25度・同側65度のいずれかで目が漏れた例は57から0になりました。[姿勢別の結果](Preview/eyes.csv)
- [Unity の測定](Preview/eyes.txt) は LocalTest の実際の視線設定と表情クリップの顔用カーブを使用。9方向×5段階の開閉と12表情×3段階の開閉、計81姿勢・左右162例を調べました。斜め4方向は水平と垂直の最大角度を組み合わせた負荷試験です。正面投影の閉眼漏れ、虹彩の裏抜けは検出0。中立復帰誤差は0.0000 mm。[Unity の数値一覧](Preview/unity-eyes.csv)
- 表情を重ねずに正面と同側25度・65度から中央9行を1 mm間隔で調べた範囲では隙間候補は0件、正面中央の列でまつげの二重線は0件でした。斜めからは鼻や目尻の周囲に細い輪郭線が出る場合があります。連続した全角度、実機でのトラッキングは検査対象外です。

![左右の目と斜め65度](Preview/Aona-Unity-eye-detail.png)
![ウィンク52度と65度](Preview/Aona-Unity-winks.png)
![表情12種類](Preview/Aona-Unity-eye-FX.png)

## v1.0.1 から引き継いだ造形

比較画像は上が v1.1.0-alpha.2、下が現在のモデルです。旧プレビューのタグは残し、通常版は v1.0.x 系で更新します。

- 耳輪、二股の対耳輪、耳甲介、耳珠、対珠、耳垂を造形し、左右それぞれ16辺で頭の皮膚とつなぎました。
- 下顎の末端を4段の丸い曲面に変更しました。発話時は耳の前を通る関節軸を基準に、顎先と頬の皮膚も口形と連動します。
- シャツの開きと首を56辺でつなぎ、鎖骨、胸鎖乳突筋、首の後ろの丸みを付けました。袖口の中心を手首に寄せ、肩の関節間隔を372 mmから361 mm、股関節間隔を166 mmから172 mmに調整しました。胸郭・背面・腰・脚の輪郭に合わせて衣装と縫い目も調整しています。
- 深い着座に向けて、白衣の裾と腿、膝のウェイト配分を変更しました。耳や首の追加後も SDK の PC 評価は Medium です。

![正面と横顔、開口、斜めからの笑顔](Preview/Aona-jaw.png)
![正面・側面・背面と肩の比較](Preview/Aona-fit.png)
![耳の造形](Preview/Aona-ears.png)
![SDK を導入した Unity での耳](Preview/Aona-Unity-ears.png)
![歩行と着座、首の動き](Preview/Aona-exercise.png)

## 引き継いだ外観と操作

[手指と表情の9秒動画](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/download/v1.0.3/Aona-Unity-motion.mp4) は Unity Editor で口形を時間指定した無音のプレビューです。

- ポニーテールは後頭部から本人の右へ流します。6本のボーンが毛束の根元から毛先まで順に動きます。
- 左右それぞれ48辺で白衣の身頃と袖をつなぎ、肘のウェイトを広げ、ステッチと折り返しを袖口の生地と一体にしました。握り込むときの親指の先を最大3.5 mm 補正しました。
- 上まつげがまぶたの途中で消える箇所を減らし、涙を頬の表面に沿わせました。以下のポニーと目元・肩の比較は上が v1.1.0-alpha.1、下が今回のモデルです。
- 顔に開口部を作り、頬、口角、唇、口腔壁、歯茎、上下の歯列、舌根と舌先まで同じメッシュでつないでいます。発話は Face のシェイプキーで変形します。口形の切り替えに画像の差し替えは使いません。

![ポニーテールの正面・側面・背面を上下で比較](Preview/Aona-Unity-ponytail.png)
![半まばたき・涙・肩の比較](Preview/Aona-Unity-comparison.png)
![笑顔と口腔の正中断面。断面だけは構造を見分けるため色分けしています](Preview/Aona-mouth.png)

## 原画からの改修

原作者によるフルスクラッチの Aona の原画を参照し、正面・側面・背面 T ポーズを設計しました。横顔の奥行き、後頭部、白衣背面は正面寄りの一枚絵から補った形です。Blender 上で顔、虹彩、口、前髪と束ごとのポニー、胴、脚、衣装を再構築しました。v1.0.0 の手の形状・指ウェイトを移し、71ボーンの階層を維持して肩、眼球、髪などの位置を合わせました。

- シャツの基準色は sRGB `#176B65`。襟、前立て、ボタン、白衣のラペル、左右のパッチポケット、袖口、折り返した裾を造形しました。
- ストレートパンツの折れと縫い目、ポケット口、ベルトループ、金具、靴の甲とソールの縫製を追加しました。専用の Aona/Ink シェーダーが色面、影と輪郭線を描きます。
- 頭頂からの位置を全高で正規化した場合、原画に対するモデルの差は、あご −0.74、瞳 −0.30、ベルト中央 +0.74、白衣裾 −0.14、パンツ裾 +0.73 ポイント。原画側は手計測、モデル側は静止時のメッシュ、眼球ボーンとバックル設計値です。原画のポーズと投影の違いを含みます。[計測結果](Preview/landmarks.json) と [指差しレンダー](Preview/Aona-comparison.png) を参照してください。

![襟、ポケットとウエスト、靴の詳細](Preview/Aona-Unity-tailoring.png)

## PC 版の確認結果

| 検査 | 結果 |
| --- | --- |
| [SDK の負荷判定](Preview/performance.txt) | 総合 Medium。69,898三角形は Good、スキンメッシュ4個が Medium。マテリアルは共通1個、4スロット。PhysBone は5個、対象14本、コライダー0個 |
| [Unity](Preview/verification.txt) | 52,211頂点、71ボーン。Humanoid 53ボーン、12表情、15口形、まばたき、視線、手指30関節、四肢、姿勢復帰を確認。禁止コンポーネント0件 |
| [耳](Preview/ears.json) | 左右の対応頂点の反転差は表示精度で0。髪との交差・非隣接面の自己交差0、静止時の頂点標本で髪まで最小4.55 mm |
| [首](Preview/neck.json) | 前後35度、傾き20度、回旋60度までを含む19姿勢で通常と笑い＋aaを検査。38標本で首の自己交差、衣装・髪・口腔との交差0。首の上端は接続のため頭の内側に入れています |
| [着座](Preview/seated.json) | 降下から膝約88度の着座と手首・足首の運動まで57標本。Body と Coat の交差、白衣下部と肘・膝の主生地の自己交差0。椅子・床との接触は対象外 |
| [ウェイト](Preview/finger-influences.csv) | 各指関節の影響頂点数は最小48。重みの和の最大誤差 1.20×10⁻⁷ 未満 |
| [手と口の連続動作](Preview/gestures.txt) | 左右各8種、24 fps で216フレーム。異なる指の交差検出0。停止中のずれと中立復帰誤差は測定精度内で0。唇中央の開きは SIL 0.68 mm、PP 0.50 mm、aa 27.36 mm |
| [口腔](Preview/oral.json) | 無表情、単独の表情・口形、表情と口形の重ね合わせ、隣接する口形間の25%、50%、75%を含む計793通り。口周辺の非隣接三角形の交差0、頭部本体の不整合辺0 |
| [髪](Preview/pony.json) | 基準姿勢と32姿勢でポニーの毛先と顔、ポニー全体と体・白衣の交差0。白衣との標本最小距離48.45 mm。Unity で根元を8°回して復帰を確認 |
| [衣服](Preview/motion.json) | 200姿勢で Body と Coat の交差、袖と身頃の非隣接面の交差、袖の自己交差、退化三角形は0件。前身頃の標本最小間隔10.85 mm。シャツ本体と白衣身頃の計5,376面はすべて四角形 |
| SDK 3.10.2 | Windows ローカルビルドに成功（2,321,586 バイト）。テスト用シーンと新規アップロード用シーンで未登録を確認。この版でクライアントを起動する Build & Test は未実施 |

[手指の一覧](Preview/Hands.png)・[15口形](Preview/Speech.png)・[表情と発話](Preview/Expressions.png)・[フレーム別測定](Preview/gestures.csv)・[腕を下ろした姿勢](Preview/Unity-lowered.png)

200姿勢の内訳は歩行56、走行48、腕上げ32、肘の屈伸30、体幹30、その他4です。[alpha.1 に同じ検査を適用した結果](Preview/motion-alpha1.json) と比較すると、1姿勢での袖・身頃の非隣接三角形ペアは最大542組から0組、袖の主生地の自己交差は最大230組から0組に減りました。改修後の未分類の検出は最大13組で、すべて接合部の共有頂点です。肘付近の三角形の最小面積は基準姿勢の1.63%から7.10%になりました。

### 口形とジェスチャーの再生

SDK 3.10.2 では `Face` 1個に15口形を割り当てています。[各口形の移動量](Preview/visemes.csv) で SIL にも1,954頂点の変化があることを確認できます。[笑顔を保持した SIL → aa → SIL](Preview/visemes.txt) では、下の歯を含む歯列は最大8.406 mm、舌は7.338 mm、口腔内壁は5.824 mm 動きました。最後の SIL、笑顔、中立姿勢への復帰誤差は表示精度内で0でした。

LocalTest を開き、`Tools → Aona Motion QA → Check gestures and speech (local)` を実行します。SDK の標準クリップから読み取った左右の手の動き、発話、表情、視線とまばたきを再生します。検査画像と測定値は `Proof/gestures` に出力されます。動画を再生成するには、libass 対応の FFmpeg を使い、そのフォルダーで次を実行します。

```powershell
ffmpeg -framerate 24 -i 'frames/pose_%04d.jpg' -vf 'pad=1152:512:0:52:color=0x172E48,ass=labels.ass' -frames:v 216 -c:v libx264 -crf 16 -pix_fmt yuv420p -movflags +faststart -an Aona-Unity-motion.mp4
```

## 確認範囲

ウェイトの検査は Unity でポーズを適用した状態、布と口腔の交差検査は Blender の標本姿勢です。指の付け根の水かき、同一平面での接触、連続衝突、すべての組み合わせは対象外です。髪同士は束を重ねています。角度によって襟付近の細い輪郭と目尻の線が残り、深く曲げた肘の内側は縮みます。

この版の VRChat クライアントでの試着、実際の音声入力、PhysBone の揺れ方、HMD、アナログ指入力、Quest、他者との同期は未検証です。配布プロジェクトには登録情報が含まれません。[ローカルテストと新規アップロードの手順](Rebuild/Unity-JA.md) を分けて記載しています。

![表情クリップ12種](Preview/Aona-Unity-faces.png)

## Blender での再生成

通常利用には同梱の FBX とアトラスを使えます。再生成用には Git と Blender 5.1 を用意し、タグ v1.0.0 が取得できるクローンで実行します。ZIP だけの場合は Git 履歴がないため、以下のクローンから始めます。

```powershell
git clone --branch v1.0.4-alpha.1 https://github.com/Xenoah/vrcavatar-aona-astra63.git vrcavatar_aona_astra63
Set-Location vrcavatar_aona_astra63
git fetch origin tag v1.0.0
blender --background --factory-startup --python-exit-code 1 --python Rebuild/main.py -- --render
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/landmarks.py
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/motion.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_oral.py -- --sweep
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_eyes.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_pony.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_hair.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/mouth_views.py
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/check_ears.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_neck.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/check_seated.py
blender --background --factory-startup --python-exit-code 1 --python Rebuild/pose_views.py
```

`Proof` に編集用 Aona.blend、Xenoah.fbx、Xenoah_Atlas.png、レンダーと検査出力を生成します。Unity で再取り込みする場合は生成した FBX とアトラスだけを各既存ファイルへコピーし、.meta の GUID を維持してください。

比較画像を再生成する場合は、別クローンで v1.1.0-alpha.2 の main.py を実行し、その Proof/Aona.blend を現在の Proof/alpha3/before.blend にコピーします。現在のモデルの生成後、同じ Blender オプションで Rebuild/ear_views.py と Rebuild/fit_views.py を実行します。

目の比較では v1.0.1 から生成した Aona.blend を Proof/eyes/v101.blend に配置し、同じオプションで Rebuild/check_eyes.py に `-- --baseline` を付けて実行してください。続いて Rebuild/eye_sections.py を実行すると縦断面を再現できます。

v1.0.2 との頭部比較は [横顔の比較手順](Rebuild/Unity-JA.md) に従ってください。書き出した FBX の再読み込みは同じ Blender 引数で `Rebuild/check_fbx.py` を実行します。

## 収録範囲

通常版のアバター、オリジナルの描画・生成・検証コード、着衣のプレビューを収録。原画ファイル、外部物理モデルとその検証データ、SDK、ビルド済みアバター、登録 ID、ローカル環境のログは配布に含めていません。依存製品の利用条件は各提供元の規定に従ってください。安定版は main、開発版の統合は develop、個別の変更は feature ブランチで管理します。
