# Aona ｜ 通常版

白衣と緑のシャツ、青いサイドポニーのPC向けアバターです。制作時のモデル名はXenoahです。正月版とRich版の追加機能は含みません。

## ローカルへの復元

1. 既存のUnityプロジェクトの外で、新しい空の場所にこのリポジトリをクローンします。制作時のEditorツールには末尾のフォルダー名を確認する処理があるため、フォルダー名は vrcavatar_aona_astra63 にします。
2. VRChat Creator Companion の Add Existing Project で登録し、Manage Project からVPMの依存関係を復元します。AvatarsとBaseはともに3.10.2です。Packages/vpm-manifest.json に版を固定しました。Unity 2022.3.22f1、Windows 64bitで開いてください。
3. Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity を開きます。既存のPrefabとFX、Expressionsの2つの表情メニュー、12表情、リップシンクと髪の設定を確認できます。確認用のシーンとアップロード準備用シーンはどちらも登録IDを空にしています。既存IDを転記しないでください。
4. Tools → Aona Motion QA → Run pose and facial checks (local) で顔、目、口形、手指と身体の回帰検査を行えます。Logs/Aona-Motion-QA-v2/result.txt に記録されます。ノーマル版はすでに生成された状態です。素材の再生成や公開の操作は必要ありません。

## 収録範囲と限界

- オリジナルの制作記録と配布時の検査値に一致するFBXとアトラス、専用のEditorツール、生成済みの表情、FX、Prefab、マテリアル、シーンを収録。元の制作時の説明では4メッシュ、59,994三角形、71ボーンです。
- Blenderの制作原稿や生成履歴そのものはこのUnityプロジェクトに含まれません。完成したUnity用データを復元するためのスナップショットです。以前から深い屈伸では裾、強く握ると指の付け根に干渉や段差が出ることがあります。
- SDK本体、認証情報、登録済みBlueprint ID、SDKのエクスポート用Prefab、キャッシュ、ローカルのログ、PC固有の起動スクリプトを除外。第三者の依存製品には各提供元の条件が適用されます。外部再配布の許諾を示すものではありません。
- 取り込み前の照合には SHA256SUMS.txt を使います。原本と異なるのは、収録したシーンの登録関連情報とこの復元用資料です。Unityで開くとインポーターがファイルの内容を変更する場合があります。