import webview

from backend.utils import APP_NAME, resource_path
from ui.bridge import MediaPullBridge


def main() -> None:
    bridge = MediaPullBridge()
    html_path = resource_path("ui/web/index.html")
    icon_path = resource_path("assets/app.ico")

    window = webview.create_window(
        title=APP_NAME,
        url=html_path.as_uri(),
        js_api=bridge,
        width=980,
        height=720,
        min_size=(900, 680),
        background_color="#FAF6F3",
        text_select=False,
    )
    bridge.attach_window(window)
    window.events.closing += bridge.shutdown

    start_kwargs = {
        "gui": "edgechromium",
        "debug": False,
    }
    if icon_path.exists():
        start_kwargs["icon"] = str(icon_path)

    try:
        webview.start(**start_kwargs)
    except TypeError:
        # Older pywebview fallback without icon argument
        start_kwargs.pop("icon", None)
        webview.start(**start_kwargs)


if __name__ == "__main__":
    main()
