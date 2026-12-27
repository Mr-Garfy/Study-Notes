# Fd-find插件使用方法

## 简介

此插件可以用于大量文件查找,也可用于简化linux自带的find grep等命令

## 安装

``sudo apt install fd-find``

## 语法

```Linux
# 递归搜索包含指定内容的文件或文件夹
fdfind 内容
# 搜索指定后缀名的文件
fafind -e 后缀     
# 通配符
fdfind -g '内容'
# 忽略大小写(默认搜索内容全小写时忽略大小写,有大写时区分大小写)
fdfind -i 内容
# 只搜索文件不搜索文件夹
fdfind -t f 内容
# 只搜索文件夹
fafind -t d 目录名
# 搜索指定路径
fafind 内容 路径
# 搜索时包含隐藏文件
fdfind -H 内容
# 不忽略.gitignore里面排除的文件
fdfind -I 内容
# 搜索时同时包含隐藏文件和gitignore的规则
fdfind -H -I 内容
```

