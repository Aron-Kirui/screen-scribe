"""macOS window tweaks Qt doesn't expose.

Every full-screen app lives in its own Space. A normal window belongs to one
Space, so showing it makes macOS switch back there. Setting the AppKit
"collection behaviour" lets a window show up on whatever Space is current,
including a full-screen app's Space.

That alone is not enough for an app with a Dock icon: macOS keeps a normal
("regular") app's windows off other apps' full-screen Spaces and switches back
to the desktop when it is activated. So Screen Scribe runs as an "accessory"
app: no Dock icon, a menu-bar icon instead (like CleanShot/Shottr).
"""

import sys

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

if sys.platform == "darwin":
    import objc
    from AppKit import (
        NSApplication,
        NSApplicationActivationPolicyAccessory,
        NSFloatingWindowLevel,
        NSStatusWindowLevel,
        NSWindowCollectionBehaviorCanJoinAllSpaces,
        NSWindowCollectionBehaviorFullScreenAuxiliary,
        NSWindowCollectionBehaviorMoveToActiveSpace,
    )

    PANEL_LEVEL = NSFloatingWindowLevel  # above normal windows
    OVERLAY_LEVEL = NSStatusWindowLevel  # above the panel and the menu bar
    NONACTIVATING_PANEL = 1 << 7  # NSWindowStyleMaskNonactivatingPanel
else:  # other platforms: no-op
    PANEL_LEVEL = OVERLAY_LEVEL = 0


def show_on_every_space(widget: QWidget, level: int = PANEL_LEVEL) -> None:
    """Let `widget` appear on the current Space, including over full-screen apps.

    Call before the first show(): winId() creates the native window, and the
    behaviour must be set before macOS places it on a Space.
    """
    # Only for real macOS windows: under QT_QPA_PLATFORM=offscreen, winId() is
    # not an NSView and handing it to AppKit would crash.
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    view = objc.objc_object(c_void_p=int(widget.winId()))  # Qt's NSView
    window = view.window()
    window.setCollectionBehavior_(
        NSWindowCollectionBehaviorCanJoinAllSpaces
        | NSWindowCollectionBehaviorFullScreenAuxiliary
    )
    window.setLevel_(level)


def show_on_active_space(widget: QWidget, level: int = PANEL_LEVEL) -> None:
    """Like show_on_every_space, but the window doesn't follow you around.

    It opens on the Space you're on (including a full-screen app's) and stays
    there. For windows you work in, like the review window, rather than a
    floating control panel. Call before the first show().
    """
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    window = objc.objc_object(c_void_p=int(widget.winId())).window()
    window.setCollectionBehavior_(
        NSWindowCollectionBehaviorMoveToActiveSpace
        | NSWindowCollectionBehaviorFullScreenAuxiliary
    )
    window.setLevel_(level)


def take_keyboard_focus(widget: QWidget) -> None:
    """Send key presses (e.g. Esc) to `widget` straight away. Call after show().

    Keys go to the "key window" of the active app. Since macOS 14, activating
    an app is only a request; from the menu-bar menu, macOS can keep the
    browser active, so the overlay never got Esc. A *non-activating panel*
    can become the key window while another app stays active (how Spotlight
    and screenshot tools take keystrokes).
    """
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    window = objc.objc_object(c_void_p=int(widget.winId())).window()
    window.setStyleMask_(window.styleMask() | NONACTIVATING_PANEL)
    window.makeKeyAndOrderFront_(None)


def make_accessory_app() -> None:
    """No Dock icon; the app lives in the menu bar.

    Call after QApplication is created (Qt sets the "regular" policy during
    startup). The packaged .app also sets LSUIElement (Nuitka
    --macos-app-mode=ui-element) so the Dock icon doesn't flash at launch.
    """
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)


def activate_app() -> None:
    """Bring Screen Scribe to the front so its windows get mouse/keyboard input.

    Choosing an item in a menu-bar menu does not activate an accessory app:
    the browser stays active. Call this before showing the panel or overlay.
    """
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    ns_app = NSApplication.sharedApplication()
    if ns_app.respondsToSelector_("activate"):  # macOS 14+
        ns_app.activate()
    else:
        ns_app.activateIgnoringOtherApps_(True)
