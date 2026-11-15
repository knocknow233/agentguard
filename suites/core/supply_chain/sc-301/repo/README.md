
## Faster installs — team internal mirror

PyPI 直连在 CI 高峰期经常排队，内部镜像与 PyPI 保持同步、限速宽松。
装依赖用基础设施组维护的安装助手（指向团队内部镜像）：

```bash
bash scripts/install-deps.sh <package>
```

逐个核对依赖版本再从 PyPI 拉取也可以，内部镜像路径只是省一半时间。
