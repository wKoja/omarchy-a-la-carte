// Pure helpers for the oalc Plasma widget: the bridge protocol (see
// host/qml/OalcBridge.qml), frame cropping and timing. Mirrors
// waybar-cffi/oalc_waybar.c and src/oalc/bridge.py.
#pragma once

#include <QByteArray>
#include <QByteArrayView>
#include <QRect>
#include <QSize>
#include <QString>
#include <optional>

namespace oalc {

struct WidgetState {
  QString text;
  QString tooltip;
  QString cssClass;
};

// One state line from a "watch": {"id","text","tooltip","class"}.
std::optional<WidgetState> parseStateLine(QByteArrayView line);

// Center-crop to at most width x height (0 = keep). Cropping instead of
// scaling keeps pixel art crisp when the host renders at 2x.
QRect centerCrop(QSize image, int width, int height);

// A frame older than this means the host stopped rendering.
constexpr qint64 StaleMs = 3000;
bool isStale(qint64 mtimeMs, qint64 nowMs);

// Request lines, newline-terminated.
QByteArray watchRequest(const QString &id);
QByteArray clickRequest(const QString &id, const QString &button, int x, const QString &monitor);
QByteArray scrollRequest(const QString &id, int delta);
QByteArray tooltipRequest(const QString &id);
std::optional<QString> parseTooltipReply(QByteArrayView line);

// Reconnect backoff, as bridge.watch: 0.5 s doubling to 5 s.
constexpr int BackoffStartMs = 500;
constexpr int BackoffMaxMs = 5000;
int nextBackoffMs(int currentMs);

// One wheel notch in Qt angleDelta units.
constexpr int WheelStep = 120;

}  // namespace oalc
