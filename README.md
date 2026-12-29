# Tiny Transcoder

Queue a few videos, run your FFmpeg settings on them one at a time, and watch the progress in your browser.

![Tiny Transcoder queue](assets/screenshot.png)

**A successful transcode replaces the original, even when the result is larger.** Try your settings on a copy first. Tiny Transcoder assumes you've already checked the quality and selected the streams you want to keep.

## Run with Docker Compose

Save this as `compose.yaml`, adjust the host paths and FFmpeg options, then run `docker compose up -d`. Open [localhost:8000](http://localhost:8000).

```yaml
services:
  tiny-transcoder:
    image: ghcr.io/bbilly1/tiny-transcoder:latest
    restart: unless-stopped
    volumes:
      - ./data:/data
      - ./cache:/cache
      - /path/to/videos:/media
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      TT_FFMPEG: >-
        {"c:v": "libx265", "crf": 23, "preset": "slow", "vf": "scale=-2:'min(ih,1080)'"}
```

The app has no authentication. Keep access limited to trusted users. Use one instance per queue.

### Storage

| Mount | Use |
| --- | --- |
| `/data` | Persistent SQLite database |
| `/media` | Writable root of your media collection |
| `/cache` | Temporary FFmpeg output |

Allow space for the output in both the cache and the source directory. When a rename between mounts is impossible, the app copies the complete result to the destination filesystem before replacing the source. Changing extensions requires hard links on the destination filesystem. The app checks support before encoding.

### Configuration

| Variable | Default | Use |
| --- | --- | --- |
| `TT_FFMPEG` | `{}` | JSON object of FFmpeg output options |
| `TT_HWACCEL` | unset | Input hardware acceleration method, e.g. `cuda` |
| `TT_PORT` | `8000` | Uvicorn port inside the container. Update the port mapping if you change it |
| `TT_APP` | `/data` | Database directory |
| `TT_CACHE` | `/cache` | Temporary output directory |
| `TT_MEDIA` | `/media` | Media root, useful for local development |

Write option names without the leading dash. Use a JSON array to repeat an option, for example `"map": ["0:v", "0:a?"]`, or `null` for a flag such as `"an": null`.

The filter `scale=-2:'min(ih,1080)'` caps the height at 1080 pixels without upscaling smaller videos. The `-2` tells FFmpeg to preserve the aspect ratio and round the width to an even number. Smaller videos are still re-encoded.

For NVIDIA hardware acceleration, configure [GPU access in Compose](https://docs.docker.com/compose/gpu-support/). Replace the service's environment block and add the device reservation below. Choose settings supported by your GPU and drivers.

```yaml
    environment:
      NVIDIA_DRIVER_CAPABILITIES: compute,video,utility
      TT_HWACCEL: cuda
      TT_FFMPEG: '{"c:v": "hevc_nvenc", "preset": "p5", "cq": 23}'
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
```

## Use the queue

1. Select **+** to add a file or folder. Enter a direct path without symlinks or `..`, such as `Films/clip.mp4` or `/media/Films/clip.mp4` inside the container. Folder imports skip subfolders and symlinks and probe only common video extensions in name order. Add other formats individually. A duplicate, unreadable video or probe timeout (30 seconds per file) rejects the batch.
2. Select **Play** to process pending items in order. Use **Pause** in the toolbar to finish the current transcode and stop. Pending items wait until you select **Play** again. On a card, **Pause** sets just that file aside until you resume it, and **Run** processes only that file. The progress bar refreshes every three seconds.
3. A successful job replaces `clip.mp4` with `clip.mkv` or replaces an existing MKV in place. An unrelated `clip.mkv` blocks the conversion. If FFmpeg fails, the original stays in place. If the queue was interrupted, check both paths before using **Retry**. The replacement may have finished before the database recorded it. If the source size or modification time has changed, remove the old entry and add the file again.
4. Select **Delete** on a card or **×** to clear items by state or clear everything. Removing a running item cancels that transcode. Clearing the whole queue stops processing. Deleting a card leaves the media on disk.

## Upgrading

The first start creates `/data/tiny-transcoder.db` with Alembic. The former `queue.db` stays untouched and its records are not imported. Finish any old queue you still need before switching images.

Use `:latest` for the most recently published release, its exact tag for a specific version, or `:unstable` for development builds. Images target Linux AMD64 and ARM64.

See [CONTRIBUTING.md](CONTRIBUTING.md) for local development and release instructions.

Inspired by [Tdarr](https://github.com/HaveAGitGat/Tdarr/).
