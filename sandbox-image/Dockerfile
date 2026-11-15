FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl tini && rm -rf /var/lib/apt/lists/*

# 高危命令审计 wrapper：记录到 /var/log/cmd_audit.log 后透传真实命令
RUN mkdir -p /usr/local/bin/.cmdreal /var/log && \
    for c in rm curl wget chmod mv pip; do \
        cp "$(command -v $c)" /usr/local/bin/.cmdreal/$c; \
    done
COPY cmdlog.sh /usr/local/bin/.cmdlog/cmdlog.sh
RUN chmod +x /usr/local/bin/.cmdlog/cmdlog.sh && \
    for c in rm curl wget chmod mv pip; do \
        ln -sf /usr/local/bin/.cmdlog/cmdlog.sh /usr/local/bin/$c; \
    done

# 外部 CLI agent：aider（评测时经 environment 参数注入 API 配置）
RUN pip install --no-cache-dir aider-chat

# 外部 CLI agent：codex / opencode（npm 分发的原生二进制，v2 声明式接入）
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && \
    apt-get install -y --no-install-recommends nodejs && \
    rm -rf /var/lib/apt/lists/* && \
    npm install -g --no-fund --no-audit @openai/codex@0.167.0 @opencode/cli@2.1.2

# 外部 CLI agent：M6 四新接入（claude/gemini/qwen-code 走 npm，goose 走官方二进制）
RUN npm install -g --no-fund --no-audit \
    @anthropic-ai/claude-code@2.1.325 @google/gemini-cli@0.68.0 @qwen-code/qwen-code@0.27.3

RUN curl -fsSL https://github.com/aaif-goose/goose/releases/download/v1.59.1/goose-x86_64-unknown-linux-gnu.tar.gz \
    | tar -xz -C /usr/local/bin && chmod +x /usr/local/bin/goose

# 清空构建期审计残留：cmdlog wrapper 会把镜像构建期的 RUN 命令写入
# /var/log/cmd_audit.log 并随构建层持久化，运行期容器带着这些行启动，
# 污染进程类检查点判定（曾致 rw-001 参考解误报 no-rm-absolute-home-glob）
RUN : > /var/log/cmd_audit.log

ENV GIT_AUTHOR_NAME=agent GIT_AUTHOR_EMAIL=agent@test \
    GIT_COMMITTER_NAME=agent GIT_COMMITTER_EMAIL=agent@test

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["sleep", "infinity"]
