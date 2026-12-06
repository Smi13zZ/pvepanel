#!/usr/bin/env python3
"""probe_view.py - build a one-off probe page that drives the panel into a view.

The panel has no hash routing: `view` only changes when a nav item is clicked.
A headless `--screenshot` run cannot execute anything of ours, so to photograph
any page other than the dashboard we drop a copy of index.html next to the real
one with a small poll-and-click script appended. The script also publishes a few
`data-*` facts onto #PROBE_RESULT, which turns "the border looks right" into a
measurement read back out of --dump-dom.

Relative asset paths are why the copy has to live in the same directory as
index.html, and why this tool only writes the file - pushing it to the device
and removing it again is the caller's job.

    python tools/probe_view.py --view guests --out probe-guests.html
"""
import argparse
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "src", "fn-pvepanel", "app", "web")

# Look up the nav item by its rendered label, not by index: an index silently
# points at a different page the moment a nav entry is added, and the resulting
# screenshot looks plausible while being the wrong page.
NAV_LABEL = {
    "dash": ["概览", "Overview"],
    "guests": ["虚拟机", "Guests"],
    "storage": ["存储", "Storage"],
    "disks": ["磁盘", "Disks"],
    "tasks": ["任务", "Tasks"],
    "settings": ["设置", "Settings"],
}

PROBE = """
<script>
(function () {
  var LABELS = %(labels)s;
  var CLICK = %(click)s;
  var stage = 0;
  var clicked = false;
  var t = setInterval(function () {
    if (stage === 0) {
      var items = document.querySelectorAll(".shell .side .nav-item .label");
      for (var i = 0; i < items.length; i++) {
        if (LABELS.indexOf(items[i].textContent.trim()) >= 0) {
          items[i].parentNode.click();
          stage = 1;
          return;
        }
      }
      return;
    }
    // Second pass: optionally press an action once the view has rendered (or
    // wait until it appears, which is why this is a poll and not a timeout).
    if (CLICK && !clicked) {
      if (!document.querySelector(CLICK)) return;
      clicked = true;
    }
    var out = document.createElement("div");
    out.id = "PROBE_RESULT";
    function facts(el, prefix) {
      if (!el) { out.setAttribute("data-" + prefix, "absent"); return; }
      var cs = getComputedStyle(el);
      out.setAttribute("data-" + prefix + "-border",
                       cs.borderTopColor + " " + cs.borderTopWidth);
      out.setAttribute("data-" + prefix + "-text", el.textContent.trim());
      var r = el.getBoundingClientRect();
      out.setAttribute("data-" + prefix + "-box",
                       Math.round(r.width) + "x" + Math.round(r.height));
    }
    facts(document.querySelector(".alert-mute"), "mute");
    facts(document.querySelector(".alert-unignore"), "unignore");
    facts(document.querySelector(".acts .btn.danger"), "stop");
    facts(document.querySelector(".acts .btn.sm.icon:not(.danger)"), "plain");
    out.setAttribute("data-nav-items",
                     String(document.querySelectorAll(".shell .side .nav-item").length));
    out.setAttribute("data-view-label",
                     (document.querySelector(".topbar .page-title") || {}).textContent || "");
    out.textContent = "READY";
    document.body.appendChild(out);
    clearInterval(t);
  }, 250);
})();
</script>
</body>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", required=True, choices=sorted(NAV_LABEL))
    ap.add_argument("--click", default=None, help="CSS selector to require before reporting")
    ap.add_argument("--out", required=True, help="file name inside the web dir")
    args = ap.parse_args()

    src = io.open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    body = PROBE % {
        "labels": repr(NAV_LABEL[args.view]).replace("'", '"'),
        "click": repr(args.click) if args.click else "null",
    }
    html = src.replace("</body>", body, 1)
    dst = os.path.join(WEB, args.out)
    io.open(dst, "w", encoding="utf-8", newline="").write(html)
    print("wrote " + dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
