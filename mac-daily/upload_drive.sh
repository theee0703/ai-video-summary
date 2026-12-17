#!/bin/bash
# 把成片（out/daily/*.mp4）上傳到 Google 雲端硬碟的「AI晶片日報」資料夾，上傳後比對檔案大小。
# 由 daily.sh 在做完影片後呼叫；也可以手動執行：bash ~/claude-ai-video-summary/daily/upload_drive.sh
# 只會新增或補傳，不會刪除雲端或本機的任何檔案。失敗只記紀錄、跳通知，不影響影片製作。
# 需要先設定好 rclone 的 gdrive 連線（rclone config create gdrive drive scope=drive.file client_id=… client_secret=…）。
OUT="$HOME/claude-ai-video-summary/out/daily"
DEST="gdrive:AI晶片日報"
LOG="$HOME/claude-ai-video-summary/daily/logs/upload.log"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
mkdir -p "$(dirname "$LOG")"
{
  echo "==== 上傳 $(date)"
  if ! command -v rclone >/dev/null; then echo "找不到 rclone"; ok=1
  else
    rclone copy "$OUT" "$DEST" --filter "- *.tmp.mp4" --filter "+ *.mp4" --filter "- *" --retries 3 --low-level-retries 10 --stats-one-line --stats 0 -v 2>&1 | grep -E "Copied|ERROR|NOTICE" | tail -50
    # 比對：本機每一支都要在雲端，而且大小相同
    rclone check "$OUT" "$DEST" --filter "- *.tmp.mp4" --filter "+ *.mp4" --filter "- *" --one-way --size-only 2>&1 | tail -20
    ok=${PIPESTATUS[0]}
  fi
  if [ "$ok" -eq 0 ]; then echo "比對完成：全部已上傳、大小一致"
  else
    echo "❌ 上傳或比對有問題（rc=$ok），下次執行會再補傳"
    osascript -e 'display notification "成片上傳 Google 雲端硬碟沒有完成，下次會自動補傳。紀錄：daily/logs/upload.log" with title "AI 晶片日報：上傳失敗"'
  fi
} >> "$LOG" 2>&1
exit 0
