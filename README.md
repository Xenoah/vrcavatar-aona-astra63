# Aona ｜ PC 通常版 v1.1.0-alpha.1

成人女性のオリジナルキャラクター Aona を、正式版 [v1.0.0](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.0.0) のリグと設定を土台に再設計しました。青い髪と本人から見て右のサイドポニー、深いティールのシャツ、白衣が標準の姿です。

![Unity での指差しと正面・側面・背面](Preview/Aona-Unity-views.png)

## 最初に確認すること

1. [プレリリース](https://github.com/Xenoah/vrcavatar-aona-astra63/releases/tag/v1.1.0-alpha.1) の PC 用 ZIP を新しい場所で展開し、末尾のフォルダー名を `vrcavatar_aona_astra63` のままにします。既存プロジェクトと分けてください。Git での取得方法は下記の「再生成」にあります。
2. VRChat Creator Companion の Add Existing Project で追加し、Manage Project で VPM 依存関係を復元します。対象は Windows 64bit、Unity 2022.3.22f1、Avatars / Base 3.10.2 です。SDK そのものは含みません。
3. `Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity` を開きます。モデル名は Xenoah。FX、2ページの表情メニュー、15口形、視線、髪の PhysBone を引き継いでいます。登録 ID は空です。
4. `Tools → Aona Motion QA → Run pose and facial checks (local)` から検査し、`Logs/Aona-Motion-QA-v2/result.txt` の末尾を確認します。プレビューの撮影と SDK のローカルビルドは [Unity の再検証手順](Rebuild/Unity-JA.md) にまとめました。

## 原画からの改修

原作者によるフルスクラッチの Aona の原画を参照し、正面・側面・背面 T ポーズを設計しました。横顔の奥行き、後頭部、白衣背面は正面寄りの一枚絵から補った形です。Blender 上で顔、虹彩、口、前髪と束ごとのポニー、胴、脚、衣装を再構築しました。v1.0.0 の手の形状・指ウェイトを移し、71ボーンの階層を維持して肩、眼球、髪などの位置を合わせました。

- シャツの基準色は sRGB `#176B65`。襟、前立て、ボタン、白衣のラペル、左右のパッチポケット、袖口、折り返した裾を造形しました。
- ストレートパンツの折れと縫い目、ポケット口、ベルトループ、金具、靴の甲とソールの縫製を追加しました。専用の Aona/Ink シェーダーが色面、影と輪郭線を描きます。
- 頭頂からの位置を全高で正規化した場合、原画に対するモデルの差は、あご −0.51、瞳 −0.56、ベルト中央 +0.74、白衣裾 −0.14、パンツ裾 +0.73 ポイント。原画側は手計測、モデル側は静止時のメッシュ、眼球ボーンとバックル設計値です。原画のポーズと投影の違いを含みます。[計測結果](Preview/landmarks.json) と [指差しレンダー](Preview/Aona-comparison.png) を参照してください。

![襟、ポケットとウエスト、靴の詳細](Preview/Aona-Unity-tailoring.png)

## 確認結果と限界

| 検査 | 結果 |
| --- | --- |
| 構成 | 4メッシュ、65,412三角形、Unity 44,457頂点。Blender のシャツ本体と白衣身頃の計5,656面は全て四角形 |
| Unity | Humanoid 53ボーンを割り当て。表情12、口形15、まばたき、視線、手指30関節、四肢、姿勢復帰を確認 |
| ウェイト | 各指関節の影響頂点数は最小48。最大正規化誤差 1.20×10⁻⁷ 未満 |
| 衣服 | 200姿勢で Body と Coat の交差0、前腕側の袖と身頃の交差0、Body と Coat の面つぶれ0。前身頃で標本測定した最小間隔 11.16 mm |
| SDK | 禁止コンポーネント0件。PC 用ローカルビルドに成功 |

[Unity の検査記録](Preview/verification.txt)・[各関節の動作](Preview/motion.txt)・[Blender での交差検査](Preview/motion.json)・[腕を下ろした姿勢](Preview/Unity-lowered.png)

交差検査は歩行56、走行48、腕上げ32、肘の屈伸30、体幹30、その他4姿勢の合計です。白衣内部の上腕側の袖と身頃には、接合部を含め最大542組の三角形の重なりがあり、姿勢により肩に細い線が見えます。深い屈伸、強く握った指、顔や髪と衣装の全ての接触、動作途中の連続衝突は保証できません。まばたきの途中で上まつげが細くなり、泣き顔の涙は角度により隠れます。実機 HMD、VRChat クライアント、ネットワーク同期は未確認です。アップロードは行っていません。

![表情クリップ12種](Preview/Aona-Unity-faces.png)

## Blender での再生成

通常利用には同梱の FBX とアトラスを使えます。再生成用には Git と Blender 5.1 を用意し、タグ v1.0.0 が取得できるクローンで実行します。ZIP だけの場合は Git 履歴がないため、以下のクローンから始めます。

```powershell
git clone --branch v1.1.0-alpha.1 https://github.com/Xenoah/vrcavatar-aona-astra63.git vrcavatar_aona_astra63
Set-Location vrcavatar_aona_astra63
git fetch origin tag v1.0.0
blender --background --factory-startup --python-exit-code 1 --python Rebuild/main.py -- --render
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/landmarks.py
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/motion.py
```

`Proof` に編集用 Aona.blend、Xenoah.fbx、Xenoah_Atlas.png、レンダーと検査出力を生成します。Unity で再取り込みする場合は生成した FBX とアトラスだけを各既存ファイルへコピーし、.meta の GUID を維持してください。

## 収録範囲

通常版のアバター、オリジナルの描画・生成・検証コード、着衣のプレビューを収録。原画ファイル、外部物理モデルとその検証データ、SDK、ビルド済みアバター、登録 ID、ローカル環境のログは配布に含めていません。依存製品の利用条件は各提供元の規定に従ってください。安定版は main、開発版の統合は develop、個別の変更は feature ブランチで管理します。
