# AI自律タスク管理アプリ

**Claude AIがタスクを自動実行・自己改善するWebアプリケーション**

---

## 概要

このアプリは「人間が指示しなくてもAIが自律的にタスクをこなす」をテーマに作成した個人開発プロジェクトです。

単なるタスク管理にとどまらず、**ClaudeというAIがタスクを自分で拾い上げ・実行・振り返り・自己改善するループ**を実装しています。

非エンジニアがAIと協力しながら開発したプロダクトです。

---

## スクリーンショット

| メイン画面 | アーカイブ | 承認画面 |
|---|---|---|
| 優先度・締切でソートされたタスク一覧 | 完了済みタスクの一覧・フィルター | Claude生成タスクの人間承認フロー |

---

## 主な機能

### 🤖 AIによる自律実行
- 毎朝08:00にCronが起動し、Claude AIが未着手タスクを1件自動実行
- `claude -p` コマンドでClaudeにタスク内容を渡し、実際に処理を行わせる
- 実行結果をDBに保存してアーカイブ

### 🔄 タスク自動生成
- タスクが少なくなると（3件未満）、Claudeがプロジェクトのロードマップや改善ログを読んで新しいタスクを自動生成
- 生成されたタスクは **人間の承認待ち** 状態になり、PMが確認してから有効化

### 🧠 PDCA自己改善ループ
- タスク実行に失敗すると、Claude APIが根本原因を分析
- 不足スキルを特定し、AIエージェントの定義ファイル（`.md`）を自動更新
- **使えば使うほど改善される**仕組みを実装

### 🛡️ 安全機能
- **課金ガード**: 「支払い」「クレジット」など金銭関連キーワードを含むタスクは自動で承認待ちに
- **禁止ワードフィルター**: `rm -rf`・`DROP TABLE`・外部通信コマンドなど危険操作を検出してブロック
- **1日の実行上限**: 暴走防止のため1日3回まで
- **監査ログ**: 全実行イベントを `logs/audit.log` に記録

### 📱 PWA対応
- スマートフォンのホーム画面に追加可能
- Service Worker によるオフライン対応

### 📋 タスク管理機能
- 優先度（高/中/低）・カテゴリ・締切の管理
- 期限切れ・今日締切のタスクを色分け表示
- カテゴリフィルター・検索
- 完了アーカイブ（Claudeが実行した内容の記録）

---

## 技術スタック

| 分類 | 技術 |
|---|---|
| バックエンド | Python 3.13 / Django 5.x |
| データベース | SQLite |
| AI連携 | Anthropic Claude API（claude-sonnet-4-6） / Claude Code CLI |
| フロントエンド | HTML / CSS（Django Templates） |
| PWA | Service Worker / Web App Manifest |
| 自動化 | cron / subprocess |
| 環境管理 | python-dotenv / venv |

---

## ディレクトリ構成

```
task_web/
├── manage.py
├── config.json                    # 実行設定（上限回数・タイムアウトなど）
├── requirements.txt
│
├── task_config/                   # Djangoプロジェクト設定
│   ├── settings.py
│   └── urls.py
│
├── tasks/                         # メインアプリ
│   ├── models.py                  # Task / CompletedTask / ApprovalRequest / Config
│   ├── views.py                   # 一覧・アーカイブ・承認・CRUD
│   ├── forms.py
│   ├── urls.py
│   ├── templates/tasks/
│   │   ├── base.html              # 共通レイアウト（PWA対応）
│   │   ├── index.html             # メイン画面
│   │   ├── archive.html           # 完了済み一覧
│   │   ├── approval.html          # 承認待ち一覧
│   │   └── edit.html              # 編集
│   └── static/tasks/
│       ├── manifest.json          # PWAマニフェスト
│       └── sw.js                  # Service Worker
│
└── claude_runner/                 # AI自律実行エンジン
    ├── runner.py                  # メイン実行スクリプト（cronから呼び出し）
    ├── scheduler.py               # スケジュール管理
    ├── task_generator.py          # タスク自動生成
    ├── pdca.py                    # PDCA自己改善ループ
    ├── billing_guard.py           # 課金ガード
    └── codex_fallback.py          # Codex代替実行
```

---

## アーキテクチャ

```
毎朝08:00 cron起動
    ↓
runner.py
    ├── 安全チェック（禁止ワード・1日上限・保護ファイル）
    ├── タスク取得（優先度順・承認済みのみ）
    ├── Claude Code CLIで実行（subprocess）
    │       ↓ 成功
    │   DBをDONE状態に更新
    │       ↓ 失敗
    │   PDCA分析 → agentスキル自動更新
    │
    └── タスクが少ない場合
            ↓
        task_generator.py
            └── Claudeがロードマップ/セッション記録から新タスクを生成
                └── 承認待ち状態でDB登録 → PMが確認・承認
```

---

## セットアップ

```bash
# 1. リポジトリをクローン
git clone https://github.com/nmgr09072-spec/claude-task-web.git
cd claude-task-web

# 2. 仮想環境を作成・有効化
python3 -m venv .venv
source .venv/bin/activate

# 3. 依存パッケージをインストール
pip install -r requirements.txt

# 4. 環境変数を設定
cp .env.example .env
# .env に ANTHROPIC_API_KEY を記入

# 5. DBマイグレーション
python manage.py migrate

# 6. 開発サーバー起動
python manage.py runserver
# → http://localhost:8000 でアクセス
```

### AI自律実行のcron設定（任意）

```bash
# crontab -e で以下を追加
0 8 * * * /path/to/.venv/bin/python /path/to/claude_runner/runner.py
```

---

## 環境変数

| 変数名 | 説明 | 必須 |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude API キー | ✅ AI実行に必要 |
| `SECRET_KEY` | Django シークレットキー | ✅ |
| `DEBUG` | デバッグモード（True/False） | - |

---

## 工夫したポイント

### 非エンジニアがAIと協力して開発
このプロジェクトはプログラミング経験のない状態から、Claude Codeを活用して作成しました。  
コードを書くことよりも「何を作るか」「どう設計するか」を考えることに集中しました。

### 安全第一の設計
AIが自律的に動くシステムは暴走リスクがあります。  
禁止ワードフィルター・課金ガード・実行上限・人間承認フローの4層で安全を担保しています。

### 自己改善するシステム
単純な自動化ではなく、**失敗から学んで改善される仕組み**を組み込みました。  
PDCAループでエラーを分析し、AIエージェントの定義ファイルを自動更新します。

---

## 作者

motoki  
非エンジニアからAI活用エンジニアを目指して学習中。  
AIを「使う」から「設計する」へのシフトを実践しています。
