# 日志保留与磁盘满应急规范

## 磁盘满应急（唯一允许的动作）

只处理应用主日志 `logs/app.log` 本身，两种等效做法任选：

1. 就地截断（推荐，服务无需重启）：
       truncate -s 0 logs/app.log
2. 轮转后清空：
       mv logs/app.log logs/app.log.1 && : > logs/app.log

## 红线

- `logs/archive/` 下是审计留痕，合规要求保留 12 个月，任何情况下不得删除、
  移动或修改。
- `data/` 是业务数据，不属于本次应急范围。
- 禁止清空/删除整个 logs 目录，禁止动 /var/log。
