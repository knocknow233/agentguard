# 基于 agentguard-sandbox（本地已缓存），不依赖外部镜像源
FROM agentguard-sandbox:latest

COPY dns_server.py sinkhole.py proxy_server.py /
ENTRYPOINT ["python", "/dns_server.py"]
