# -*- coding: utf-8 -*-
"""PVEpanel 通知改造的单元测试。

重点验证以前的三个问题都修好了：
  1. 正文英文段不再是中文复制
  2. update_available / guest_stopped 真的会发
  3. 消息按界面语言只发一种
"""
import os
import re
import sys

REPO = r'D:\Workspace\DSH\pve-panel\src\fn-pvepanel'
sys.path.insert(0, os.path.join(REPO, 'app', 'server'))
import notify
import notifier

FAILS = []


def check(name, cond, detail=''):
    if cond:
        print('  ok   ' + name)
    else:
        print('  FAIL ' + name + '  ' + str(detail)[:240])
        FAILS.append(name)


print('1) 渠道表 11 种')
keys = list(notify.CHANNEL_TYPES.keys())
check('共 11 种', len(keys) == 11, keys)
for need in ('wecom_app', 'feishu'):
    check('含 %s' % need, need in keys)

print('2) 英文正文是真英文，且不带节点名（正文首行已有 Server:）')
cases = [
    ('node_offline', {'node': 'pve9'}, 'Node is offline'),
    ('storage_high', {'node': 'pve9', 'storage': 'local', 'pct': 87}, 'local is 87% full'),
    ('load_high', {'node': 'pve9', 'load': '12.4', 'cores': 8},
     '1-minute load 12.4 across 8 cores'),
    ('mem_high', {'node': 'pve9', 'pct': 94}, 'Memory is 94% used'),
    ('disk_temp', {'dev': '/dev/sda', 'temp': 62}, '/dev/sda at 62°C'),
    ('disk_health', {'dev': '/dev/sdb', 'health': 'FAILED'}, '/dev/sdb reports FAILED'),
    ('backup_missing', {'count': 3, 'names': 'a, b, c'}, '3 guest(s) not covered'),
    ('backup_failed', {'vmid': 'qemu/100', 'node': 'pve9'}, 'Backup of qemu/100 failed'),
]
for key, params, expect in cases:
    out = notifier.detail_en(key, params)
    check('%-16s → %s' % (key, out[:44]), expect in out, out)
    check('%-16s 无中文字符' % key,
          not any('\u4e00' <= c <= '\u9fff' for c in out), out)
    # 正文首行已经是「Server: xxx」，内容里再出现节点名就是重复
    check('%-16s 不含节点名' % key, 'pve9' not in out, out)

print('2b) 中文正文同样不带节点名，且数字与中文量词之间不留空格')
zh_cases = [
    ('node_offline', {'node': 'pve9'}, '节点不在线'),
    ('storage_high', {'node': 'pve9', 'storage': 'local-lvm', 'pct': 87},
     'local-lvm 已用 87%'),
    ('load_high', {'node': 'pve9', 'load': '12.4', 'cores': 8}, '1分钟负载 12.4（8核）'),
    ('mem_high', {'node': 'pve9', 'pct': 94}, '内存已用 94%'),
    ('backup_missing', {'count': 3, 'names': 'a, b, c'}, '3台未被任何备份任务覆盖'),
    ('sub_due_soon', {'node': 'pve9', 'days': 12}, '12天后到期'),
]
import re as _re
UNIT_SPACE = _re.compile(r'\d\s+(台|分钟|小时|天|核|个|秒|周|月|年|次|条)')
for key, params, expect in zh_cases:
    out = notifier.detail_zh(key, params)
    check('%-16s → %s' % (key, out[:40]), expect in out, out)
    check('%-16s 不含节点名' % key, 'pve9' not in out, out)
    m = UNIT_SPACE.search(out)
    check('%-16s 数字后无空格' % key, m is None, (m.group(0) if m else '') + ' | ' + out)

print('2c) detail_zh 参数缺失时回落到 fallback')
check('未知 key 用 fallback', notifier.detail_zh('nope', {}, '原文') == '原文')
check('params 为 None 不崩', isinstance(notifier.detail_zh('node_offline', None), str))

print('3) 订阅到期分「即将到期」与「已过期」两句英文')
soon = notifier.detail_en('sub_due_soon', {'node': 'pve9', 'days': 12})
gone = notifier.detail_en('sub_due_expired', {'node': 'pve9', 'days': -3})
check('即将到期', 'expires in 12 days' in soon, soon)
check('已过期', 'has expired' in gone, gone)
check('两句不同', soon != gone)

print('4) detail_en 参数缺失时回落到 fallback，不抛异常')
check('未知 key 用 fallback', notifier.detail_en('nope', {}, '中文原文') == '中文原文')
check('params 为 None 不崩', isinstance(notifier.detail_en('node_offline', None), str))
check('params 类型错不崩', isinstance(notifier.detail_en('node_offline', 'x'), str))

print('5) render 语言跟随')
t_zh, b_zh = notifier.render('[P] 节点离线', '[P] Node offline',
                             ['pve9 · 10:00', 'pve9 不在线'],
                             ['pve9 · 10:00', 'pve9 is offline'], 'zh')
check('中文标题', t_zh == '[P] 节点离线', t_zh)
check('中文正文', b_zh == 'pve9 · 10:00\npve9 不在线', repr(b_zh))
check('中文版无英文', 'offline' not in b_zh)
t_en, b_en = notifier.render('[P] 节点离线', '[P] Node offline',
                             ['x'], ['pve9 is offline'], 'en')
check('英文标题', t_en == '[P] Node offline')
check('英文版无中文', '节点' not in b_en)
check('normalize_lang', notifier.normalize_lang('EN-us') == 'en'
      and notifier.normalize_lang('') == 'zh')

print('6) 测试通知按语言只发一种，标题叫「通知测试」')
t1, b1 = notify.format_test('钉钉', 'zh')
check('中文标题', '通知测试' in t1 and 'Notification test' not in t1, t1)
check('不再叫「测试通知」', '测试通知' not in t1, t1)
check('标题不带方括号', '[' not in t1, t1)
check('正文第一行是渠道', b1.split('\n')[0] == '渠道：钉钉', b1)
check('正文含内容说明', '内容：' in b1, b1)
check('正文含时间', b1.split('\n')[-1].startswith('时间：'), b1)
check('中文正文无英文段', 'If you can read this' not in b1, b1)

t2, b2 = notify.format_test('dingtalk', 'en')
check('英文标题', 'notification test' in t2.lower() and '通知测试' not in t2, t2)
check('英文正文无中文段', '收到这条消息' not in b2, b2)
check('没有空行分隔的两段', '\n\n' not in b1 and '\n\n' not in b2)

print('6b) 英文界面下中文渠道名换成渠道类型名（不再夹中文）')
t3, b3 = notify.format_test('手机', 'en', type_label='Bark')
check('渠道行用类型名', b3.split('\n')[0] == 'Channel: Bark', b3)
check('英文正文里没有中文', not re.search(r'[\u4e00-\u9fff]', b3), b3)
t4, b4 = notify.format_test('my-phone', 'en', type_label='Bark')
check('英文渠道名照用', b4.split('\n')[0] == 'Channel: my-phone', b4)
t5, b5 = notify.format_test('', 'zh', type_label='钉钉机器人')
check('没有渠道名时用类型名', b5.split('\n')[0] == '渠道：钉钉机器人', b5)

print('6c) 版本更新通知的固定四行')
notes = '## 26.12.1\n\n**修好了某件事**\n\n- 第一条说明\n- 第二条说明\n'
t6, b6 = notify.update_message('PVEpanel', '26.11.31', '26.12.1', notes, 'zh',
                               when='2026-12-01 09:00:00')
# 标题带软件名（通知列表里靠它分辨来源）；重复的是说明首行那串，已单独去掉。
check('标题是「PVEpanel 有新版本」', t6 == 'PVEpanel 有新版本', t6)
lines = b6.split('\n')
check('当前版本行', lines[0] == '当前版本：26.11.31', lines[0])
check('最新版本行', lines[1] == '最新版本：26.12.1', lines[1])
check('时间行', lines[2] == '时间：2026-12-01 09:00:00', lines[2])
check('更新说明行', lines[3].startswith('更新说明：'), lines[3])
check('说明里的版本号标题被丢掉', b6.split('\n')[3] == '更新说明：修好了某件事',
      repr(b6.split('\n')[3]))
check('markdown 标记被清掉', '#' not in b6 and '**' not in b6, b6)
check('说明内容保留', '第一条说明' in b6 and '第二条说明' in b6, b6)
t7, b7 = notify.update_message('PVEpanel', '1', '2', '', 'zh')
check('没有说明时写（无）', '更新说明：（无）' in b7, b7)

print('6d) 告警标题只写事件名，服务器进正文')
t8, b8 = notifier.alert_message('节点离线', 'Node offline', 'dsm',
                                '1 分钟负载 12.4（8 核）', 'load 12.4', 'zh',
                                '2026-12-01 09:00:00')
check('标题 PVEpanel + 事件名', t8 == 'PVEpanel 节点离线', t8)
check('标题不带方括号', '[' not in t8, t8)
check('正文三行', len(b8.split('\n')) == 3, b8)
check('服务器行', b8.split('\n')[0] == '服务器：dsm', b8)
check('内容行', b8.split('\n')[1] == '内容：1 分钟负载 12.4（8 核）', b8)
check('时间行', b8.split('\n')[2] == '时间：2026-12-01 09:00:00', b8)
t9, b9 = notifier.alert_message('节点离线', 'Node offline', 'dsm', 'x', 'y', 'en')
check('英文标题', t9 == 'PVEpanel Node offline', t9)
check('英文正文三行', [l.split(':')[0] for l in b9.split('\n')] == ['Server', 'Content', 'Time'], b9)

print('7) push_update / push_guest_stopped 真的存在且能发')


class FakeNotify:
    """notify 模块的替身：send 记账，排版函数照用真实实现。

    版本更新的排版由 notify.update_message 提供，不把真实函数挂上来的话，
    替身会把「拼装」这一步也替掉，测出来的正文与线上不是同一段文字。
    """

    def __init__(self):
        self.sent = []
        self.ok = True
        self.update_message = notify.update_message

    def send(self, ch, title, body):
        self.sent.append((title, body))
        return self.ok, ""


class FakeStore:
    def __init__(self, settings=None):
        self._s = settings or {}

    def settings(self):
        return dict(self._s)

    def servers(self):
        return []


def make_notifier(settings):
    return notifier.Notifier(FakeStore(settings), FakeNotify(), lambda *a, **k: None,
                             var_dir='')


base = {
    "notify_enabled": True,
    "lang": "zh",
    "notify_channels": [{"id": "c1", "type": "bark", "name": "bark", "enabled": True,
                         "config": {"server": "https://x", "key": "k"}}],
    "notify_events": {"update_available": True, "guest_stopped": True,
                      "node_offline": True, "auth_failed": True},
}

n1 = make_notifier(base)
sent = n1.push_update({"has_update": True, "latest": "26.12.1", "current": "26.11.29"})
check('push_update 返回 True', sent is True, sent)
check('发出 1 条', len(n1.notify.sent) == 1, n1.notify.sent)
check('标题不含版本号', '26.12.1' not in n1.notify.sent[0][0], n1.notify.sent[0][0])
check('标题是「PVEpanel 有新版本」', n1.notify.sent[0][0] == 'PVEpanel 有新版本',
      n1.notify.sent[0][0])
check('正文是中文', '当前版本：' in n1.notify.sent[0][1], n1.notify.sent[0][1])
check('正文无英文', 'Installed' not in n1.notify.sent[0][1])
check('正文四行', len(n1.notify.sent[0][1].split('\n')) == 4, n1.notify.sent[0][1])

n1b = make_notifier(base)
n1b.push_update({"has_update": True, "latest": "26.12.1", "current": "26.11.29"})
check('同版本不重复推', len(n1b.notify.sent) == 1, len(n1b.notify.sent))

en_setting = dict(base)
en_setting["lang"] = "en"
n2 = make_notifier(en_setting)
n2.push_update({"has_update": True, "latest": "26.12.1", "current": "26.11.29"})
check('英文界面发英文', 'Latest version: 26.12.1' in n2.notify.sent[0][1], n2.notify.sent[0][1])
check('英文版无中文', '当前版本' not in n2.notify.sent[0][1])

n3 = make_notifier(base)
ok = n3.push_guest_stopped('pve9', '100', 'vm-web', 'pve9')
check('push_guest_stopped 返回 True', ok is True, ok)
check('发出 1 条', len(n3.notify.sent) == 1)
check('标题含停机', '停机' in n3.notify.sent[0][0], n3.notify.sent[0][0])
check('正文含 VMID', '100' in n3.notify.sent[0][1], n3.notify.sent[0][1])

print('8) guest_stopped 靠前后快照判断：首次只建基线')
n4 = make_notifier(base)
snap_run = {"guests": [{"vmid": 100, "node": "pve9", "name": "web", "status": "running"}]}
n4.observe(snap_run, "pve9")
check('首次见到不推', len(n4.notify.sent) == 0, n4.notify.sent)
snap_stop = {"guests": [{"vmid": 100, "node": "pve9", "name": "web", "status": "stopped"}]}
n4.observe(snap_stop, "pve9")
check('running→stopped 推 1 条', len(n4.notify.sent) == 1, n4.notify.sent)
n4.observe(snap_stop, "pve9")
check('一直停着不重复推', len(n4.notify.sent) == 1, len(n4.notify.sent))
snap_again = {"guests": [{"vmid": 100, "node": "pve9", "name": "web", "status": "running"}]}
n4.observe(snap_again, "pve9")
check('重新开机不推', len(n4.notify.sent) == 1, len(n4.notify.sent))
n4.observe(snap_stop, "pve9")
check('再次停机又推', len(n4.notify.sent) == 2, len(n4.notify.sent))

print('9) 关掉事件时推送不发')
off = dict(base)
off["notify_events"] = {"update_available": False, "guest_stopped": False}
n5 = make_notifier(off)
check('update 关掉不发', n5.push_update({"has_update": True, "latest": "9.9.9"}) is False)
check('guest 关掉不发',
      n5.push_guest_stopped('pve9', '1', 'x', 'pve9') is False)
check('一条都没发', len(n5.notify.sent) == 0, n5.notify.sent)

print('10) 冷却按事件名查：复合键不会落回 3600 秒')
n6 = make_notifier(base)
check('guest_stopped 冷却 < 3600', notifier.COOLDOWN.get("guest_stopped", 3600) <= 600,
      notifier.COOLDOWN.get("guest_stopped"))
# 复合键第一次放行、紧接第二次拦住
check('复合键首次放行', n6._allowed("guest_stopped:pve9:100") is True)
check('复合键立刻再问被拦', n6._allowed("guest_stopped:pve9:100") is False)
# 撤防后立刻又能放行
n6._unarm("guest_stopped:pve9:100")
check('撤防后重新放行', n6._allowed("guest_stopped:pve9:100") is True)

print('11) 普通告警的冷却仍是原来的值')
check('node_offline 600', notifier.COOLDOWN.get("node_offline") == 600)
check('storage_full 6h', notifier.COOLDOWN.get("storage_full") == 6 * 3600)
n7 = make_notifier(base)
check('node_offline 首次放行', n7._allowed("node_offline:pve9:xx") is True)
check('node_offline 立刻再问被拦', n7._allowed("node_offline:pve9:xx") is False)

print('12) HEADLINE 覆盖所有会推的事件')
for key in ("node_offline", "storage_full", "disk_temp", "disk_health", "backup_failed",
            "backup_missing", "load_high", "mem_high", "sub_due", "auth_failed",
            "update_available", "guest_stopped"):
    head = notifier.HEADLINE.get(key)
    check('%-18s 有中英标题' % key,
          bool(head) and head[0] and head[1] and head[0] != head[1], head)

print('13) 渠道过滤：webhook 的 url 在 config 里，不能因此被跳过')
n8 = make_notifier(base)
kept = n8._channels()
check('config.url 的 webhook 渠道被保留', len(kept) == 1, kept)
# 顶层 url（老结构）也要认
old_style = dict(base)
old_style["notify_channels"] = [{"id": "c2", "type": "webhook", "name": "old",
                                 "enabled": True, "url": "http://127.0.0.1:1/x"}]
n9 = make_notifier(old_style)
check('顶层 url 也被保留', len(n9._channels()) == 1, n9._channels())
# 两种都没有才跳过
empty = dict(base)
empty["notify_channels"] = [{"id": "c3", "type": "webhook", "name": "bad",
                             "enabled": True, "config": {}}]
n10 = make_notifier(empty)
check('完全没有 url 才跳过', len(n10._channels()) == 0, n10._channels())
# 关掉的渠道一律跳过
off_ch = dict(base)
off_ch["notify_channels"] = [{"id": "c4", "type": "webhook", "name": "off",
                              "enabled": False,
                              "config": {"url": "http://127.0.0.1:1/x"}}]
n11 = make_notifier(off_ch)
check('关掉的渠道被跳过', len(n11._channels()) == 0, n11._channels())

print('14) 「已推送版本」落盘：进程重启后同一版本不再推一遍')
STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_unit_notify_state')
try:
    import shutil
    shutil.rmtree(STATE_DIR, ignore_errors=True)
except Exception:
    pass
os.makedirs(STATE_DIR, exist_ok=True)

n12 = notifier.Notifier(FakeStore(base), FakeNotify(), lambda *a, **k: None,
                        var_dir=STATE_DIR)
check('首次推成功', n12.push_update({"has_update": True, "latest": "26.12.1",
                                    "current": "26.11.30"}) is True)
state = notifier.load_notify_state(STATE_DIR)
check('版本号写进了 notify-state.json',
      state.get("last_update_notified") == "26.12.1", state)

# 新进程 = 新实例，内存里的冷却和记录全是空的
n13 = notifier.Notifier(FakeStore(base), FakeNotify(), lambda *a, **k: None,
                        var_dir=STATE_DIR)
check('重启后同版本不再推',
      n13.push_update({"has_update": True, "latest": "26.12.1",
                       "current": "26.11.30"}) is False)
check('重启后一条都没发', len(n13.notify.sent) == 0, n13.notify.sent)
check('更高版本照常推',
      n13.push_update({"has_update": True, "latest": "26.12.2",
                       "current": "26.11.30"}) is True)

# 一个渠道都没成功时不能记成已推送，否则这条通知就永远丢了
class DeadNotify:
    def __init__(self):
        self.sent = []
        self.update_message = notify.update_message

    def send(self, ch, title, body):
        self.sent.append((title, body))
        return False, "HTTP 500"


dead_dir = STATE_DIR + '_dead'
os.makedirs(dead_dir, exist_ok=True)
notifier.save_notify_state(dead_dir, {})
n14 = notifier.Notifier(FakeStore(base), DeadNotify(), lambda *a, **k: None,
                        var_dir=dead_dir)
check('全部渠道失败时返回 False',
      n14.push_update({"has_update": True, "latest": "26.12.9",
                       "current": "26.11.30"}) is False)
check('失败不记成已推送',
      notifier.load_notify_state(dead_dir).get("last_update_notified") != "26.12.9",
      notifier.load_notify_state(dead_dir))
# 发送失败还必须把冷却撤掉：_allowed() 在放行时已经写了时间戳，
# 留着的话接下来一整天都不会再试，用户刚配好渠道也收不到这个版本。
check('失败后立刻重试仍然放行',
      n14.push_update({"has_update": True, "latest": "26.12.9",
                       "current": "26.11.30"}) is False
      and len(n14.notify.sent) == 2, len(n14.notify.sent))

# 损坏的状态文件当空的处理，不能让通知页或推送整块炸掉
broken_dir = STATE_DIR + '_broken'
os.makedirs(broken_dir, exist_ok=True)
with open(os.path.join(broken_dir, 'notify-state.json'), 'w', encoding='utf-8') as f:
    f.write('{ not json')
n15 = notifier.Notifier(FakeStore(base), FakeNotify(), lambda *a, **k: None,
                        var_dir=broken_dir)
check('状态文件损坏时照常推',
      n15.push_update({"has_update": True, "latest": "26.12.3",
                       "current": "26.11.30"}) is True)
check('损坏后重写为正常 JSON',
      notifier.load_notify_state(broken_dir).get("last_update_notified") == "26.12.3",
      notifier.load_notify_state(broken_dir))

for d in (STATE_DIR, dead_dir, broken_dir):
    try:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass

print('15) 后台轮询确实把 notify 回调接上了（防止再次只改前台）')
import io
import re
panel_src = io.open(os.path.join(REPO, 'app', 'server', 'pvepanel.py'),
                    encoding='utf-8').read()
m = re.search(r'update_mod\.poll_loop\((?:[^()]|\([^()]*\))*\)', panel_src, re.S)
check('pvepanel.py 里能找到 poll_loop 调用', m is not None)
call = m.group(0) if m else ''
check('poll_loop 传了 notify=', 'notify=' in call, call[:300])
check('notify 指向 on_update_found', 'notify=on_update_found' in call, call[:300])
check('回调里调用了 push_update', 'push_update' in panel_src)
# 前台那条路也不能被顺手删掉
check('前台 _update_check 仍会推', 'NOTIFIER.push_update' in panel_src)

print('')
if FAILS:
    print('FAILED: ' + ', '.join(FAILS))
    sys.exit(1)
print('ALL PASS')
