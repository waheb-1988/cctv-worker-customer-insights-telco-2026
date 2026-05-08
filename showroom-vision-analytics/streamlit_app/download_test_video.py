import requests
import os

dest = os.path.join(os.path.dirname(__file__), "test_video.mp4")

urls = [
    "https://videos.pexels.com/video-files/855564/855564-hd_1920_1080_24fps.mp4",
    "https://cdn.pixabay.com/video/2015/12/01/1014-148019783_medium.mp4",
    "https://media.w3.org/2010/05/sintel/trailer_hd.mp4",
    "https://www.learningcontainer.com/wp-content/uploads/2020/05/sample-mp4-file.mp4",
    "https://filesamples.com/samples/video/mp4/sample_1280x720_surfing_with_audio.mp4",
]

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

for url in urls:
    try:
        print(f"Trying: {url[:70]}")
        r = requests.get(url, timeout=25, stream=True, headers=headers, allow_redirects=True)
        ct = r.headers.get("Content-Type", "")
        print(f"  Status: {r.status_code}  Content-Type: {ct[:40]}")
        if r.status_code == 200 and "video" in ct:
            with open(dest, "wb") as f:
                total = 0
                for chunk in r.iter_content(65536):
                    f.write(chunk)
                    total += len(chunk)
                    if total > 30 * 1024 * 1024:
                        break
            sz = os.path.getsize(dest)
            print(f"  SUCCESS: {sz / 1024 / 1024:.1f} MB saved to {dest}")
            break
        else:
            print("  Skipped (wrong status/content-type)")
    except Exception as e:
        print(f"  ERROR: {type(e).__name__}: {e}")
else:
    print("All URLs failed.")
