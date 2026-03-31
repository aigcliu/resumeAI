# Security Policy

## 报告安全漏洞

如果你发现了安全漏洞，请**不要**通过公开的 Issue 报告。

请通过以下方式私密报告：
- 发送邮件到项目维护者邮箱
- 或使用 GitHub 的 [Private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability) 功能

## 安全最佳实践

部署 ResumeAI 时，请确保：

1. **修改默认密码** — 首次部署后立即修改 `DEFAULT_ADMIN_PASSWORD`
2. **设置强 JWT 密钥** — `JWT_SECRET_KEY` 至少 32 个字符（`openssl rand -hex 32`）
3. **配置 CORS** — 在 `.env` 中设置 `CORS_ORIGINS` 为实际前端域名
4. **使用 HTTPS** — 生产环境务必启用 SSL/TLS
5. **保护 .env 文件** — 确保 `.env` 不被提交到版本控制
6. **保护 API Key** — `LLM_API_KEY`、`IMAP_PASSWORD` 等敏感信息仅通过环境变量配置
