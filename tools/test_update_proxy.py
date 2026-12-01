# -*- coding: utf-8 -*-
"""PVEpanel 更新代理的单测：地址收敛、opener 生成、保存即时生效。"""
import os
import sys

REPO = r'D:\Workspace\DSH\pve-panel\src\fn-pvepanel'
sys.path.insert(0, os.path.join(REPO, 'app', 'server'))
import update

FAILS = []


def check(name, cond, detail=''):
    if cond:
        print('  ok   ' + name)
    else:
        print('  FAIL ' + name + '  ' + str(detail)[:200])
        FAILS.append(name)


print('1) 代理地址收敛')
cases = [
    ('', '', '空值 = 直连'),
    ('   ', '', '只有空格 = 直连'),
    (None, '', 'None = 直连'),
    ('http://192.168.1.2:7890', 'http://192.168.1.2:7890', 'http 原样'),
    ('https://proxy.local:8443', 'https://proxy.local:8443', 'https 原样'),
    ('192.168.1.2:7890', 'http://192.168.1.2:7890', '缺协议自动补 http://'),
    ('127.0.0.1:8080', 'http://127.0.0.1:8080', '本机地址'),
    ('http://u:p@host:3128', 'http://u:p@host:3128', '带认证'),
    ('socks5://127.0.0.1:1080', '', 'socks 不支持 -> 直连'),
    ('ftp://x', '', '非 http 协议 -> 直连'),
]
for raw, want, label in cases:
    got = update.normalize_proxy(raw)
    check('%-26s -> %r' % (label, want), got == want, got)

print('\n2) 不支持的协议能被识别（用于提示用户）')
check('socks5 被识别', update.proxy_unsupported('socks5://127.0.0.1:1080') is True)
check('http 不算', update.proxy_unsupported('http://x:1') is False)
check('空值不算', update.proxy_unsupported('') is False)
check('host:port 不算', update.proxy_unsupported('1.2.3.4:8080') is False)

print('\n3) set_proxy / get_proxy 成对')
update.set_proxy('')
check('清空后 get 为空', update.get_proxy() == '', update.get_proxy())
applied = update.set_proxy('192.168.1.9:8888')
check('保存时返回收敛值', applied == 'http://192.168.1.9:8888', applied)
check('get 与 set 一致', update.get_proxy() == applied, update.get_proxy())
applied2 = update.set_proxy('socks5://x:1')
check('不支持的协议收敛为空', applied2 == '', applied2)
check('get 也跟着空', update.get_proxy() == '', update.get_proxy())

print('\n4) _opener：没配代理时返回 None（保持 urllib 默认行为）')
update.set_proxy('')
check('未配代理 -> None', update._opener('https://api.github.com') is None)

print('\n5) _opener：配了代理时返回带 ProxyHandler 的 opener')
update.set_proxy('http://127.0.0.1:7890')
op = update._opener('https://api.github.com')
check('返回 opener', op is not None)
if op is not None:
    handlers = [h.__class__.__name__ for h in op.handlers]
    check('含 ProxyHandler', 'ProxyHandler' in handlers, handlers)
    # 真的走了代理配置
    ph = next(h for h in op.handlers if h.__class__.__name__ == 'ProxyHandler')
    check('https 走代理', ph.proxies.get('https') == 'http://127.0.0.1:7890',
          ph.proxies)
    check('http 走代理', ph.proxies.get('http') == 'http://127.0.0.1:7890',
          ph.proxies)

update.set_proxy('')

print('')
if FAILS:
    print('FAILED: ' + ', '.join(FAILS))
    sys.exit(1)
print('ALL PASS')
