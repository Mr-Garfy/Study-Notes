# 问题记录

## Linux(Ubuntu 26.04+Niri+Fcitx5)下无法使用中文输入法

### 1.问题描述

在Ubuntu 26.04(Wayland+Niri窗口管理器)环境下,部分应用无法切换中文输入,或手动切换中文输入后仍不出现候选词,只能输入字母,目前发现的应用有微信, wps

**阶段一(修复前)**

- **微信**:无法切换输入法, 无法输入中文
- **WPS**: 无法切换输入法, 无法输入中文
- 浏览器, 终端输入法正常



**阶段二(修复环境变量后)**

- **WPS**: 恢复正常
- **微信**: 可以切换输入法,但是出现新问题,候选框出现一瞬间闪退,并被niri识别为应用窗口占据半个屏幕

## 2.环境信息

- 系统: Ubuntu 26.04.1 LTS 
- 桌面环境: Niri(Wayland 合成器)
- 输入法框架: Fcitx5 5.1.19
- 会话类型: `XDG_SESSION_TYPE=wayland`
- 内核: 7.0.0-34-generic

## 3.原因分析

### 3.1 阶段一: 完全无法切换无法输入中文

发现是环境变量值错误或未填写:

### 3.2 阶段二: 微信候选框异常

**原因分析**

- 微信是Electron应用, 在Wayland 原生模式下与Fcitx5的候选窗口通信不稳定,导致候选框闪退
- Niri 默认将Fcitx5 的候选框当做普通应用窗口平铺,导致候选框占据半个屏幕

## 4.解决方案

## 4.1 修正环境变量(解决阶段一)

在`~/.config/niri/config.kdl`的`binds { }`块外面(顶层)写环境变量即可, 实测生效

- `QT_IM_MODULE=fcitx`
- `GTK_IM_MODULE=fcitx`
- `XMODIFIERS=@im=fcitx`

同时保证Fcitx5自启动:

`spawn-at-startup "fcitx5" "-d"`

### 4.2配置Niri窗口规则(解决阶段二:候选框变成大窗口)

在`~/.config/niri/config.kdl`中添加

```
window-rule {
    match app-id="org.fcitx.Fcitx5-qt"
    open-floating true
}
# 添加完成后重载niri配置
niri msg action load-config-file
```

### 4.3 强制微信使用X11模式(解决阶段二:候选框闪退)

修改微信启动器:

 `sudo nano  /usr/share/applications/wechat.desktop`

将`Exec=`行改为:

`Exec=env WAYLAND_DISPLAY= DISPLAY=:0 QT_QPA_PLATFORM=xcb GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx /usr/bin/wechat %U`

## 5.验证

1. 注销并重新登录
2. 检查环境变量`echo $QT_IM_MODULE #应输出fcitx`
3. 打开wps和微信测试输入

`记录时间:2026.10.01`
