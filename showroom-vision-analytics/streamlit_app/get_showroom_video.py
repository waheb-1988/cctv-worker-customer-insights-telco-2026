"""
Try to download a retail/store video from Pexels.
Falls back to generating a realistic synthetic telecom-showroom video.
"""
import os, requests, cv2, numpy as np, math, time

DEST = os.path.join(os.path.dirname(__file__), "showroom_telco.mp4")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# ── Pexels store/retail video IDs ─────────────────────────────────────────────
PEXELS_IDS = [
    ("4116338",  "hd_1920_1080_25fps"),
    ("3252022",  "hd_1920_1080_30fps"),
    ("4549174",  "hd_1920_1080_25fps"),
    ("5699514",  "hd_1920_1080_25fps"),
    ("6804068",  "hd_1920_1080_25fps"),
    ("3255440",  "hd_1920_1080_25fps"),
    ("5486723",  "hd_1920_1080_30fps"),
    ("8327450",  "hd_1920_1080_25fps"),
    ("8154493",  "hd_1920_1080_25fps"),
    ("3571264",  "hd_1920_1080_25fps"),
]

def try_pexels():
    for vid_id, quality in PEXELS_IDS:
        url = f"https://videos.pexels.com/video-files/{vid_id}/{vid_id}-{quality}.mp4"
        try:
            print(f"  Trying Pexels {vid_id} …")
            r = requests.get(url, timeout=20, stream=True, headers=HEADERS)
            if r.status_code == 200 and "video" in r.headers.get("Content-Type", ""):
                with open(DEST, "wb") as f:
                    total = 0
                    for chunk in r.iter_content(65536):
                        f.write(chunk)
                        total += len(chunk)
                        if total > 50 * 1024 * 1024:
                            break
                sz = os.path.getsize(DEST)
                print(f"  Downloaded {sz/1024/1024:.1f} MB  ✓")
                return True
        except Exception as e:
            print(f"  {type(e).__name__}")
    return False

# ── Synthetic telecom showroom ─────────────────────────────────────────────────
def draw_store_background(frame, W, H):
    """Draw a perspective-style telecom showroom interior."""
    frame[:] = (45, 45, 50)

    # Floor (lighter tile pattern)
    for y in range(H // 2, H, 60):
        cv2.line(frame, (0, y), (W, y), (60, 60, 65), 1)
    for x in range(0, W, 80):
        cv2.line(frame, (x, H // 2), (x, H), (60, 60, 65), 1)

    # Back wall
    cv2.rectangle(frame, (0, 0), (W, H // 2), (35, 35, 42), -1)

    # Ceiling lights
    for lx in range(W // 8, W, W // 4):
        cv2.ellipse(frame, (lx, 0), (50, 10), 0, 0, 180, (220, 220, 180), -1)
        cv2.line(frame, (lx, 10), (lx, 40), (180, 180, 140), 1)

    # Display counters (back wall)
    counter_y = H // 2 - 60
    for i, (label, color) in enumerate([
        ("PHONES", (30, 80, 160)),
        ("PLANS", (20, 130, 80)),
        ("ACCESSORIES", (120, 50, 30)),
    ]):
        cx = int(W * (i + 1) / 4)
        cv2.rectangle(frame, (cx - 80, counter_y - 100), (cx + 80, counter_y + 10), color, -1)
        cv2.rectangle(frame, (cx - 80, counter_y - 100), (cx + 80, counter_y + 10), (200, 200, 200), 1)
        cv2.putText(frame, label, (cx - 55, counter_y - 45),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1)
        # Phones on display
        for j in range(3):
            px = cx - 50 + j * 40
            cv2.rectangle(frame, (px, counter_y - 90), (px + 25, counter_y - 20), (180, 180, 200), -1)
            cv2.rectangle(frame, (px + 3, counter_y - 87), (px + 22, counter_y - 28), (10, 10, 20), -1)

    # Service desk (center-front)
    desk_y = int(H * 0.60)
    cv2.rectangle(frame, (W // 2 - 140, desk_y), (W // 2 + 140, desk_y + 30), (80, 55, 30), -1)
    cv2.rectangle(frame, (W // 2 - 140, desk_y), (W // 2 + 140, desk_y + 30), (120, 90, 60), 2)
    cv2.putText(frame, "SERVICE DESK", (W // 2 - 80, desk_y + 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 170, 100), 1)

    # Brand sign
    cv2.rectangle(frame, (W // 2 - 180, 10), (W // 2 + 180, 55), (0, 60, 160), -1)
    cv2.putText(frame, "TELCO SHOWROOM", (W // 2 - 160, 42),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)

    return frame


class Person:
    """Simulates a person (worker or customer) in the showroom."""

    WORKER_COLOR   = (0,  200, 60)
    CUSTOMER_COLOR = (60, 140, 255)

    def __init__(self, pid, role, W, H, start_x=None, start_y=None):
        self.pid  = pid
        self.role = role  # "worker" | "customer"
        self.W, self.H = W, H
        self.x = float(start_x or np.random.randint(50, W - 50))
        self.y = float(start_y or np.random.randint(int(H * 0.5), H - 30))
        self.vx, self.vy = 0.0, 0.0
        self.target_x = self.x
        self.target_y = self.y
        self.idle_frames = 0
        self.color = self.WORKER_COLOR if role == "worker" else self.CUSTOMER_COLOR

        # Workers stay near desk; customers wander between display zones
        self.desk_x = W // 2
        self.desk_y = int(H * 0.60)
        self._new_target()

    def _new_target(self):
        if self.role == "worker":
            # Workers move between service desk and display areas
            zone = np.random.choice(["desk", "display"])
            if zone == "desk":
                self.target_x = self.desk_x + np.random.randint(-100, 100)
                self.target_y = self.desk_y - 40
            else:
                self.target_x = np.random.randint(100, self.W - 100)
                self.target_y = np.random.randint(int(self.H * 0.52), int(self.H * 0.65))
            self.idle_frames = np.random.randint(30, 90)
        else:
            # Customers move to display counters or desk
            zone = np.random.choice(["phones", "plans", "accessories", "desk", "exit"])
            zones = {
                "phones":      (self.W // 4,       int(self.H * 0.48)),
                "plans":       (self.W // 2,       int(self.H * 0.48)),
                "accessories": (3 * self.W // 4,   int(self.H * 0.48)),
                "desk":        (self.desk_x,       self.desk_y - 50),
                "exit":        (np.random.randint(0, self.W), int(self.H * 0.95)),
            }
            tx, ty = zones[zone]
            self.target_x = tx + np.random.randint(-60, 60)
            self.target_y = ty + np.random.randint(-20, 20)
            self.idle_frames = np.random.randint(40, 120)

    def update(self):
        if self.idle_frames > 0:
            self.idle_frames -= 1
            return
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        dist = math.hypot(dx, dy)
        if dist < 5:
            self._new_target()
        else:
            speed = 1.5 if self.role == "worker" else 1.2
            self.x += dx / dist * speed
            self.y += dy / dist * speed
        self.x = np.clip(self.x, 20, self.W - 20)
        self.y = np.clip(self.y, int(self.H * 0.45), self.H - 20)

    def draw(self, frame):
        cx, cy = int(self.x), int(self.y)
        # Scale person size with Y (perspective)
        scale = 0.6 + 0.4 * (cy - self.H * 0.45) / (self.H * 0.55)
        bw = int(35 * scale)
        bh = int(85 * scale)
        x1, y1 = cx - bw, cy - bh
        x2, y2 = cx + bw, cy
        cv2.rectangle(frame, (x1, y1), (x2, y2), self.color, 2)
        # Head
        head_r = int(12 * scale)
        cv2.circle(frame, (cx, y1 - head_r), head_r, self.color, -1)
        # Label
        tag = f"{self.role}#{self.pid}"
        (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.45 * scale, 1)
        cv2.rectangle(frame, (x1, y1 - th - 4), (x1 + tw + 4, y1), self.color, -1)
        cv2.putText(frame, tag, (x1 + 2, y1 - 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45 * scale, (255, 255, 255), 1)


def make_synthetic_video():
    W, H   = 1280, 720
    FPS    = 24
    FRAMES = 480   # 20 seconds

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out    = cv2.VideoWriter(DEST, fourcc, FPS, (W, H))

    np.random.seed(42)
    workers   = [Person(i,     "worker",   W, H,
                        start_x=W//2 + (i-1)*120,
                        start_y=int(H*0.60)) for i in range(3)]
    customers = [Person(i + 10, "customer", W, H) for i in range(5)]
    people    = workers + customers

    bg = np.zeros((H, W, 3), dtype=np.uint8)
    draw_store_background(bg, W, H)

    for f in range(FRAMES):
        frame = bg.copy()

        # Subtle flicker (CCTV look)
        noise = np.random.randint(-5, 5, (H, W, 3), dtype=np.int8).astype(np.int16)
        frame = np.clip(frame.astype(np.int16) + noise, 0, 255).astype(np.uint8)

        for p in people:
            p.update()
        # Draw back-to-front (depth sort)
        for p in sorted(people, key=lambda p: p.y):
            p.draw(frame)

        # HUD overlay
        ts = f"Frame {f+1:03d}/{FRAMES} | Showroom Telco Analytics"
        cv2.rectangle(frame, (0, 0), (len(ts) * 10 + 10, 26), (0, 0, 0), -1)
        cv2.putText(frame, ts, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 180), 1)

        # Zone labels
        for label, x in [("PHONES ZONE", W//4 - 60), ("PLANS ZONE", W//2 - 55),
                          ("ACCESSORIES", 3*W//4 - 65)]:
            cv2.putText(frame, label, (x, H//2 - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (160, 160, 160), 1)

        out.write(frame)

    out.release()
    sz = os.path.getsize(DEST)
    print(f"Synthetic showroom video ready: {sz/1024/1024:.1f} MB | {FRAMES} frames @ {FPS}fps")


# ── Main ──────────────────────────────────────────────────────────────────────
print("Looking for a real telecom/store video …")
if not try_pexels():
    print("No download succeeded — generating synthetic showroom video …")
    make_synthetic_video()

print(f"\nOutput: {DEST}")
