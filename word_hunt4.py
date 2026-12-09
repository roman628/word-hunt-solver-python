"""Word Hunt Solver 4 - fast, animated, family-grouped solver for 4x4 Word Hunt.

Type the 16 letters row by row (it solves on the 16th letter), then:
  SPACE / Right   next word family (main word + easy variants on the same path)
  Left            previous family
  Up / Down       step through the variants manually (pauses auto-cycling)
  X               "the game rejected this word" - hides it forever
  Backspace       edit the board      Esc / Enter   new board
  F11             fullscreen
"""
import math
import os
import re
import sys
import time

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import QApplication, QWidget

N = 4
GAME_SECONDS = 80
MAX_VARIANTS = 8
MAX_PATHS_PER_WORD = 16

RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
REJECT_FILE = os.path.join(APP_DIR, "rejected_words.txt")

NEIGHBORS = []
for _i in range(N * N):
    _r, _c = divmod(_i, N)
    NEIGHBORS.append(tuple(
        rr * N + cc
        for rr in (_r - 1, _r, _r + 1) for cc in (_c - 1, _c, _c + 1)
        if 0 <= rr < N and 0 <= cc < N and (rr, cc) != (_r, _c)))


def score(n):
    if n < 3:
        return 0
    return {3: 100, 4: 400, 5: 800}.get(n, 1400 + 400 * (n - 6))


# ----------------------------------------------------------------- solving

class Solver:
    def __init__(self):
        with open(os.path.join(RES_DIR, "wh3_words.txt"), "r") as f:
            self.blob = f.read()
        self.rank = {}
        try:
            with open(os.path.join(RES_DIR, "frequent_words.txt"), "r") as f:
                for i, line in enumerate(f):
                    self.rank.setdefault(line.strip().lower(), i)
        except OSError:
            pass
        self.rejected = set()
        try:
            with open(REJECT_FILE, "r") as f:
                self.rejected = set(w.strip().lower() for w in f if w.strip())
        except OSError:
            pass

    def reject(self, word):
        self.rejected.add(word)
        try:
            with open(REJECT_FILE, "a") as f:
                f.write(word + "\n")
        except OSError:
            pass

    def find(self, board):
        """board: 16-char string -> {word: [path, ...]} (path = tuple of cell indexes)."""
        letters = "".join(sorted(set(board)))
        counts = {ch: board.count(ch) for ch in letters}
        cands = re.findall(r"^[%s]{3,16}$" % letters, self.blob, re.M)
        trie = {}
        for w in cands:
            if any(w.count(ch) > k for ch, k in counts.items()):
                continue
            node = trie
            for ch in w:
                node = node.setdefault(ch, {})
            node["$"] = w
        found = {}

        def dfs(cell, node, path, used):
            node = node.get(board[cell])
            if node is None:
                return
            path = path + (cell,)
            used |= 1 << cell
            w = node.get("$")
            if w is not None:
                lst = found.setdefault(w, [])
                if len(lst) < MAX_PATHS_PER_WORD:
                    lst.append(path)
            for nb in NEIGHBORS[cell]:
                if not used & (1 << nb):
                    dfs(nb, node, path, used)

        for cell in range(N * N):
            dfs(cell, trie, (), 0)
        return found

    def families(self, found, exclude=()):
        """Group words into [(main_word, main_path, [(word, path), ...]), ...].

        Each word appears exactly once across all families. Variants are words
        traced along the main path: a slice of it, or the same start with a
        different last 1-2 tiles.
        """
        remaining = set(found) - self.rejected - set(exclude)
        inf = float("inf")
        rank = self.rank
        order = sorted(remaining, key=lambda w: (-len(w), rank.get(w, inf), w))

        path2word = {}
        tails = {}
        for w in remaining:
            for p in found[w]:
                path2word.setdefault(p, w)
                n = len(p)
                for cp in range(max(2, n - 2), n):
                    if cp == 2 and n != 3:
                        continue
                    tails.setdefault(p[:cp], []).append((w, p))

        def variants(main, P):
            got = {}
            n = len(P)
            for i in range(n):
                for j in range(i + 3, n + 1):
                    if j - i == n:
                        continue
                    w = path2word.get(P[i:j])
                    if w is not None and w in remaining and w != main and w not in got:
                        got[w] = P[i:j]
            for cp in range(2, n + 1):
                for w, q in tails.get(P[:cp], ()):
                    if w in remaining and w != main and w not in got:
                        got[w] = q
            return got

        fams = []
        for main in order:
            if main not in remaining:
                continue
            best = None
            for P in found[main]:
                got = variants(main, P)
                if len(got) > MAX_VARIANTS:
                    keep = sorted(got, key=lambda w: (-len(w), rank.get(w, inf), w))[:MAX_VARIANTS]
                    got = {w: got[w] for w in keep}
                total = sum(score(len(w)) for w in got)
                if best is None or total > best[0]:
                    best = (total, P, got)
            _, P, got = best
            remaining.discard(main)
            remaining.difference_update(got)

            def trace_order(item, P=P):
                w, q = item
                shared = 0
                for a, b in zip(P, q):
                    if a != b:
                        break
                    shared += 1
                # words starting at the same tile first, longest first
                return (0 if q[0] == P[0] else 1, -len(w), -shared, w)

            fams.append((main, P, sorted(got.items(), key=trace_order)))
        return fams


# ---------------------------------------------------------------------- UI

BG = QColor(18, 20, 28)
PANEL = QColor(28, 32, 44)
TILE = QColor(52, 58, 78)
TILE_EMPTY = QColor(36, 40, 54)
TILE_ON = QColor(240, 214, 150)
TEXT = QColor(235, 238, 245)
DIM = QColor(130, 138, 160)
MAIN_COL = QColor(255, 86, 86)
VAR_COLS = [QColor(70, 200, 255), QColor(120, 230, 130), QColor(255, 190, 70),
            QColor(210, 130, 255), QColor(255, 130, 200), QColor(110, 240, 220)]
START_COL = QColor(60, 220, 110)


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Word Hunt Solver 4")
        self.setGeometry(100, 100, 800, 600)
        self.setMinimumSize(520, 400)
        self.setFocusPolicy(Qt.StrongFocus)
        ico = os.path.join(RES_DIR, "icon.ico")
        if os.path.exists(ico):
            self.setWindowIcon(QIcon(ico))

        self.solver = Solver()
        self.letters = ""       # typed board letters
        self.solved = False
        self.found = {}
        self.fams = []
        self.idx = 0
        self.phase = 0          # 0 = main word, 1.. = variants
        self.phase_t0 = time.perf_counter()
        self.group_t0 = self.phase_t0
        self.auto = True
        self.solve_ms = 0.0
        self.t_solved = 0.0
        self.msg = ""

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    # ------------------------------------------------------------ logic
    def solve(self):
        t0 = time.perf_counter()
        self.found = self.solver.find(self.letters)
        self.fams = self.solver.families(self.found)
        self.solve_ms = (time.perf_counter() - t0) * 1000
        self.solved = True
        self.idx = 0
        self.t_solved = time.perf_counter()
        self.msg = ""
        self.group_t0 = time.perf_counter()
        self.set_phase(0)

    def set_phase(self, p, auto=True):
        self.phase = p
        self.auto = auto
        self.phase_t0 = time.perf_counter()

    def phases(self):
        """[(word, path, color)] for the current family: main then variants."""
        if not self.fams:
            return []
        main, P, var = self.fams[self.idx]
        out = [(main, P, MAIN_COL)]
        for i, (w, q) in enumerate(var):
            out.append((w, q, VAR_COLS[i % len(VAR_COLS)]))
        return out

    @staticmethod
    def phase_times(n, is_main):
        trace = 0.13 * n + 0.15
        hold = 1.1 if is_main else 0.75
        return trace, hold

    def tick(self):
        if self.solved and self.fams and self.auto:
            ph = self.phases()
            word = ph[self.phase][0]
            trace, hold = self.phase_times(len(word), self.phase == 0)
            if len(ph) > 1 and time.perf_counter() - self.phase_t0 > trace + hold:
                self.set_phase((self.phase + 1) % len(ph))
        self.update()

    def go(self, d):
        if not self.fams:
            return
        self.idx = max(0, min(len(self.fams) - 1, self.idx + d))
        self.group_t0 = time.perf_counter()
        self.set_phase(0)

    def reject_current(self):
        ph = self.phases()
        if not ph:
            return
        word = ph[self.phase][0]
        self.solver.reject(word)
        shown = [w for m, _, var in self.fams[:self.idx] for w in [m] + [v for v, _ in var]]
        self.fams = self.fams[:self.idx] + self.solver.families(self.found, exclude=shown)
        self.idx = min(self.idx, max(0, len(self.fams) - 1))
        self.msg = "Hid %s for good" % word.upper()
        self.group_t0 = time.perf_counter()
        self.set_phase(0)

    def new_board(self):
        self.letters = ""
        self.solved = False
        self.fams = []
        self.msg = ""

    def add_letters(self, text):
        for ch in text.lower():
            if "a" <= ch <= "z" and len(self.letters) < 16:
                self.letters += ch
        if len(self.letters) == 16:
            self.solve()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
            return
        if self.solved:
            if k in (Qt.Key_Space, Qt.Key_Right):
                self.go(1)
            elif k == Qt.Key_Left:
                self.go(-1)
            elif k in (Qt.Key_Down, Qt.Key_Up):
                n = len(self.phases())
                if n:
                    self.set_phase((self.phase + (1 if k == Qt.Key_Down else -1)) % n, auto=False)
            elif k == Qt.Key_X:
                self.reject_current()
            elif k == Qt.Key_Backspace:
                self.solved = False
                self.letters = self.letters[:-1]
            elif k in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Delete):
                self.new_board()
            return
        if k == Qt.Key_Backspace:
            self.letters = self.letters[:-1]
        elif k in (Qt.Key_Escape, Qt.Key_Delete):
            if self.isFullScreen() and not self.letters:
                self.showNormal()
            self.letters = ""
        elif k == Qt.Key_V and e.modifiers() & Qt.ControlModifier:
            self.add_letters(QApplication.clipboard().text())
        elif not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self.add_letters(e.text())

    def mousePressEvent(self, e):
        if self.solved:
            self.go(1 if e.button() == Qt.LeftButton else -1)

    # ---------------------------------------------------------- drawing
    def font(self, px, bold=True):
        f = QFont("Segoe UI")
        f.setPixelSize(max(8, int(px)))
        f.setBold(bold)
        return f

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, BG)

        m = max(10, min(W, H) * 0.025)
        side_min = max(210, W * 0.30)
        bs = min(H - 2 * m, W - 3 * m - side_min)
        bx, by = m, (H - bs) / 2
        cell = bs / N
        self._cell, self._bx, self._by = cell, bx, by

        now = time.perf_counter()
        ph = self.phases() if self.solved else []
        cur = ph[self.phase] if ph else None
        on = {}
        main_on = set()
        if cur:
            on = {c: i for i, c in enumerate(cur[1])}
            main_on = set(ph[0][1])

        # tiles
        gap = cell * 0.06
        rad = cell * 0.14
        for i in range(N * N):
            r, c = divmod(i, N)
            rect = QRectF(bx + c * cell + gap, by + r * cell + gap, cell - 2 * gap, cell - 2 * gap)
            has = i < len(self.letters)
            if i in main_on:
                col = QColor(TILE_ON)
            elif i in on:
                vc = cur[2]
                col = QColor((vc.red() + 255) // 2, (vc.green() + 255) // 2, (vc.blue() + 255) // 2)
            else:
                col = TILE if has else TILE_EMPTY
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(rect, rad, rad)
            if self.phase and i in on:
                p.setPen(QPen(cur[2], max(2, cell * 0.045)))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect, rad, rad)
            if not self.solved and i == len(self.letters):
                pulse = 0.5 + 0.5 * math.sin(now * 6)
                p.setPen(QPen(QColor(90, 170, 255, int(120 + 135 * pulse)), max(2, cell * 0.04)))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect, rad, rad)

        # paths: main always solid, every variant translucent, one variant lit in turn
        if cur:
            nvar = len(ph) - 1
            mword, mpath, _ = ph[0]
            trace0, _ = self.phase_times(len(mword), True)
            self.draw_path(p, mpath, MAIN_COL, min(1.0, (now - self.group_t0) / trace0), now,
                           width=0.22, alpha=255, start=START_COL, head=True)
            for i in range(1, len(ph)):
                if i != self.phase:
                    self.draw_path(p, ph[i][1], ph[i][2], 1.0, now, width=0.05, alpha=125,
                                   offset=self.lane(i, nvar), arrows=0.55)
            if self.phase:
                word, path, col = cur
                trace, _ = self.phase_times(len(word), False)
                self.draw_path(p, path, col, min(1.0, (now - self.phase_t0) / trace), now,
                               width=0.10, alpha=255, offset=self.lane(self.phase, nvar),
                               arrows=0.8, start=col, head=True, outline=True)

        # letters + step numbers
        for i in range(min(len(self.letters), 16)):
            r, c = divmod(i, N)
            rect = QRectF(bx + c * cell, by + r * cell, cell, cell)
            p.setFont(self.font(cell * 0.5))
            p.setPen(QColor(25, 25, 30) if (i in on or i in main_on) else (TEXT if not cur else QColor(150, 156, 176)))
            p.drawText(rect, Qt.AlignCenter, self.letters[i].upper())
            if i in on:
                p.setFont(self.font(cell * 0.17))
                p.setPen(QColor(90, 60, 20))
                p.drawText(rect.adjusted(cell * 0.13, cell * 0.09, 0, 0), Qt.AlignLeft | Qt.AlignTop, str(on[i] + 1))

        # side panel
        sx = bx + bs + m
        sw = W - sx - m
        panel = QRectF(sx, m, sw, H - 2 * m)
        p.setPen(Qt.NoPen)
        p.setBrush(PANEL)
        p.drawRoundedRect(panel, 12, 12)
        pad = max(10, sw * 0.05)
        x0, x1 = sx + pad, sx + sw - pad
        y = m + pad
        u = max(11.0, min(sw / 17.0, H / 30.0))   # base text unit

        if not self.solved:
            p.setPen(TEXT)
            p.setFont(self.font(u * 1.5))
            p.drawText(QRectF(x0, y, x1 - x0, u * 2), Qt.AlignLeft | Qt.AlignVCenter, "Type the board")
            y += u * 2.4
            p.setPen(DIM)
            p.setFont(self.font(u, False))
            txt = ("Type the 16 letters row by row,\nleft to right. It solves on the\n16th letter - no Enter needed.\n\n"
                   "%d / 16\n\nBackspace  fix a letter\nEsc  clear\nCtrl+V  paste\nF11  fullscreen" % len(self.letters))
            p.drawText(QRectF(x0, y, x1 - x0, H), Qt.AlignLeft | Qt.AlignTop, txt)
            p.end()
            return

        if not ph:
            p.setPen(TEXT)
            p.setFont(self.font(u * 1.3))
            p.drawText(QRectF(x0, y, x1 - x0, u * 4), Qt.AlignLeft | Qt.TextWordWrap, "No words found.\nEsc for a new board.")
            p.end()
            return

        word, path, col = cur
        # game clock
        left = GAME_SECONDS - (now - self.t_solved)
        bar = QRectF(x0, y, x1 - x0, u * 0.45)
        p.setBrush(QColor(50, 56, 74))
        p.drawRoundedRect(bar, 3, 3)
        if left > 0:
            p.setBrush(QColor(90, 200, 120) if left > 20 else QColor(255, 120, 80))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * left / GAME_SECONDS, bar.height()), 3, 3)
        y += u * 1.0
        p.setPen(DIM)
        p.setFont(self.font(u * 0.8, False))
        fam_pts = sum(score(len(w)) for w, _, _ in ph)
        p.drawText(QRectF(x0, y, x1 - x0, u * 1.2), Qt.AlignLeft | Qt.AlignVCenter,
                   "Group %d / %d" % (self.idx + 1, len(self.fams)))
        p.drawText(QRectF(x0, y, x1 - x0, u * 1.2), Qt.AlignRight | Qt.AlignVCenter,
                   "%ds" % max(0, int(left)) if left > 0 else "time!")
        y += u * 1.6

        # big current word, auto-shrunk to fit
        big = u * 2.6
        f = self.font(big)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(word.upper())
        if tw > x1 - x0:
            big *= (x1 - x0) / tw
            p.setFont(self.font(big))
        p.setPen(col)
        p.drawText(QRectF(x0, y, x1 - x0, u * 3.2), Qt.AlignLeft | Qt.AlignVCenter, word.upper())
        y += u * 3.3
        p.setPen(TEXT)
        p.setFont(self.font(u * 0.95))
        tag = "MAIN WORD" if self.phase == 0 else "VARIANT %d of %d" % (self.phase, len(ph) - 1)
        p.drawText(QRectF(x0, y, x1 - x0, u * 1.3), Qt.AlignLeft | Qt.AlignVCenter,
                   "%s  -  %d pts" % (tag, score(len(word))))
        y += u * 1.9

        # word list for this family
        row = u * 1.55
        foot = u * 5.4
        avail = panel.bottom() - pad - foot - y
        if len(ph) * row > avail:
            row = max(u * 1.0, avail / len(ph))
        for i, (w, _, c) in enumerate(ph):
            rr = QRectF(x0, y, x1 - x0, row)
            if i == self.phase:
                bgc = QColor(c)
                bgc.setAlpha(60)
                p.setPen(Qt.NoPen)
                p.setBrush(bgc)
                p.drawRoundedRect(rr.adjusted(-pad * 0.4, 0, pad * 0.4, 0), 5, 5)
            p.setFont(self.font(row * (0.68 if i == 0 else 0.6), i == self.phase or i == 0))
            p.setPen(c)
            p.drawText(rr, Qt.AlignLeft | Qt.AlignVCenter, w.upper())
            p.drawText(rr, Qt.AlignRight | Qt.AlignVCenter, str(score(len(w))))
            y += row

        # footer
        fy = panel.bottom() - pad - foot
        p.setPen(QColor(60, 66, 86))
        p.drawLine(QPointF(x0, fy), QPointF(x1, fy))
        fy += u * 0.4
        done = sum(score(len(w)) for m_, _, var in self.fams[:self.idx] for w in [m_] + [v for v, _ in var])
        total = sum(score(len(w)) for m_, _, var in self.fams for w in [m_] + [v for v, _ in var])
        p.setFont(self.font(u * 0.9))
        p.setPen(TEXT)
        p.drawText(QRectF(x0, fy, x1 - x0, u * 1.3), Qt.AlignLeft | Qt.AlignVCenter,
                   "This group: %d pts" % fam_pts)
        fy += u * 1.25
        p.setFont(self.font(u * 0.75, False))
        p.setPen(DIM)
        info = self.msg or "%d words, %.0f ms  -  %d / %d pts shown" % (
            sum(1 + len(v) for _, _, v in self.fams), self.solve_ms, done + fam_pts, total)
        p.drawText(QRectF(x0, fy, x1 - x0, u * 1.2), Qt.AlignLeft | Qt.AlignVCenter, info)
        fy += u * 1.25
        p.drawText(QRectF(x0, fy, x1 - x0, u * 2.4), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   "SPACE next   ← back   ↑↓ variant\nX not a word   ESC new board   F11 full")
        p.end()

    def center(self, cell_idx):
        r, c = divmod(cell_idx, N)
        return QPointF(self._bx + (c + 0.5) * self._cell, self._by + (r + 0.5) * self._cell)

    def lane(self, i, n):
        """Small fixed shift per variant so overlapping paths sit side by side."""
        ang = 2 * math.pi * (i - 1) / max(1, n) + 0.6
        r = self._cell * 0.085
        return (math.cos(ang) * r, math.sin(ang) * r)

    def draw_path(self, p, path, col, prog, now, width=0.2, alpha=255, offset=(0.0, 0.0),
                  arrows=1.0, start=None, head=False, outline=False):
        cell = self._cell
        ox, oy = offset
        pts = [self.center(c) + QPointF(ox, oy) for c in path]
        segs = []
        total = 0.0
        for a, b in zip(pts, pts[1:]):
            d = math.hypot(b.x() - a.x(), b.y() - a.y())
            segs.append((a, b, d, total))
            total += d
        lim = total * prog

        def at(dist):
            for a, b, d, s in segs:
                if dist <= s + d:
                    t = (dist - s) / d
                    return (QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t),
                            (b.x() - a.x()) / d, (b.y() - a.y()) / d)
            a, b, d, s = segs[-1]
            return QPointF(b), (b.x() - a.x()) / d, (b.y() - a.y()) / d

        qp = QPainterPath(pts[0])
        for a, b, d, s in segs:
            if lim >= s + d:
                qp.lineTo(b)
            else:
                if lim > s:
                    qp.lineTo(at(lim)[0])
                break
        p.setBrush(Qt.NoBrush)
        if outline:
            p.setPen(QPen(QColor(15, 16, 22, 230), cell * (width + 0.05), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(qp)
        lc = QColor(col)
        lc.setAlpha(alpha)
        p.setPen(QPen(lc, cell * width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(qp)

        if start is not None:
            p.setPen(QPen(start, cell * 0.055))
            p.drawEllipse(pts[0], cell * (0.36 if width > 0.15 else 0.27), cell * (0.36 if width > 0.15 else 0.27))

        # flowing arrows showing the trace direction
        spacing = cell * 0.34
        off = (now * cell * 1.3) % spacing
        size = cell * 0.075 * arrows
        ac = QColor(255, 255, 255, 235) if alpha == 255 else QColor(col.red(), col.green(), col.blue(), min(255, alpha + 90))
        p.setPen(QPen(ac, cell * 0.035 * max(0.7, arrows), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        d = off
        while d < lim:
            pt, dx, dy = at(d)
            near = min(math.hypot(pt.x() - q.x(), pt.y() - q.y()) for q in pts)
            if near > cell * 0.27:
                tip = QPointF(pt.x() + dx * size, pt.y() + dy * size)
                l = QPointF(pt.x() - dx * size - dy * size * 1.3, pt.y() - dy * size + dx * size * 1.3)
                r = QPointF(pt.x() - dx * size + dy * size * 1.3, pt.y() - dy * size - dx * size * 1.3)
                p.drawPolyline(QPolygonF([l, tip, r]))
            d += spacing

        if not head or not segs:
            return
        # end arrowhead once fully traced, moving finger dot while tracing
        k = 1.0 if width > 0.15 else 0.7
        if prog >= 1.0:
            pt, dx, dy = at(total)
            s2 = cell * 0.17 * k
            base = QPointF(pt.x() + dx * cell * 0.22, pt.y() + dy * cell * 0.22)
            poly = QPolygonF([
                QPointF(base.x() + dx * s2, base.y() + dy * s2),
                QPointF(base.x() - dy * s2 * 0.8, base.y() + dx * s2 * 0.8),
                QPointF(base.x() + dy * s2 * 0.8, base.y() - dx * s2 * 0.8)])
            p.setPen(QPen(QColor(20, 20, 26), cell * 0.02))
            p.setBrush(col)
            p.drawPolygon(poly)
        else:
            pt = at(lim)[0]
            p.setPen(QPen(QColor(255, 255, 255), cell * 0.03))
            p.setBrush(col)
            p.drawEllipse(pt, cell * 0.13 * k, cell * 0.13 * k)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--solve":      # headless check
        s = Solver()
        t0 = time.perf_counter()
        found = s.find(sys.argv[2].lower())
        fams = s.families(found)
        ms = (time.perf_counter() - t0) * 1000
        for m, P, var in fams[:40]:
            print(m.upper(), score(len(m)), P, " ".join(w for w, _ in var))
        allw = [w for m, _, var in fams for w in [m] + [v for v, _ in var]]
        print("%d words in %d groups, %d unique, %.1f ms" % (len(allw), len(fams), len(set(allw)), ms))
        return
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    w = App()
    w.show()
    if len(sys.argv) > 1 and sys.argv[1].isalpha():
        w.add_letters(sys.argv[1])
    if "--shot" in sys.argv:                                  # self-test screenshot
        out = sys.argv[sys.argv.index("--shot") + 1]
        QTimer.singleShot(int(sys.argv[sys.argv.index('--shot') + 2]) if len(sys.argv) > sys.argv.index('--shot') + 2 else 1600, lambda: (w.grab().save(out), app.quit()))
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
