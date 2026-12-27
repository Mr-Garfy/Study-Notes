# Git问题记录

## 中文文件名现实成\数字\数字...

### 1. 原因

这是因为git 默认把非ASCII码字符转义成十六进制了,

### 2. 解决办法

执行如下命令:`git config --global core.quotepath false`