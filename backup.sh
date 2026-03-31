#!/bin/bash
# ResumeAI 自动备份脚本
# 备份数据库和简历文件，保留最近7天
# 建议加入 crontab: 0 2 * * * /path/to/resumeAI/backup.sh

# 自动定位项目根目录（脚本所在目录）
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKUP_DIR="${BASE_DIR}/backups"
DB_PATH="${BASE_DIR}/data/resume_ai.db"
RESUME_DIR="${BASE_DIR}/resumes"
KEEP_DAYS=7

DATE=$(date +%Y%m%d_%H%M%S)
TODAY_DIR="${BACKUP_DIR}/${DATE}"

mkdir -p "${TODAY_DIR}"

# 1. 备份数据库（使用 sqlite3 .backup 保证一致性）
if [ -f "${DB_PATH}" ]; then
    sqlite3 "${DB_PATH}" ".backup '${TODAY_DIR}/resume_ai.db'"
    echo "[${DATE}] 数据库备份完成: ${TODAY_DIR}/resume_ai.db"
else
    echo "[${DATE}] 数据库文件不存在，跳过"
fi

# 2. 备份简历文件（增量压缩）
if [ -d "${RESUME_DIR}" ] && [ "$(ls -A ${RESUME_DIR} 2>/dev/null)" ]; then
    tar -czf "${TODAY_DIR}/resumes.tar.gz" -C "${BASE_DIR}" resumes/
    echo "[${DATE}] 简历文件备份完成: ${TODAY_DIR}/resumes.tar.gz"
else
    echo "[${DATE}] 无简历文件，跳过"
fi

# 3. 清理超过 KEEP_DAYS 天的旧备份
find "${BACKUP_DIR}" -maxdepth 1 -type d -mtime +${KEEP_DAYS} -exec rm -rf {} \;
echo "[${DATE}] 已清理 ${KEEP_DAYS} 天前的旧备份"

echo "[${DATE}] 备份完成"
