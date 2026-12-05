#include "oalcframe.h"

#include <QFileInfo>
#include <QPainter>
#include <QQuickWindow>
#include <unistd.h>

#include "logic.h"

using namespace oalc;

static QString defaultRuntimeDir() {
  QString base = qEnvironmentVariable("XDG_RUNTIME_DIR");
  if (base.isEmpty()) base = QStringLiteral("/run/user/%1").arg(getuid());
  return base + QStringLiteral("/oalc");
}

OalcFrame::OalcFrame(QQuickItem *parent) : QQuickPaintedItem(parent), m_runtimeDir(defaultRuntimeDir()) {
  m_timer.setInterval(33);
  connect(&m_timer, &QTimer::timeout, this, &OalcFrame::poll);
}

void OalcFrame::setPluginId(const QString &id) {
  if (id == m_pluginId) return;
  m_pluginId = id;
  emit pluginIdChanged();
  restart();
}

void OalcFrame::setRuntimeDir(const QString &dir) {
  const QString value = dir.isEmpty() ? defaultRuntimeDir() : dir;
  if (value == m_runtimeDir) return;
  m_runtimeDir = value;
  emit runtimeDirChanged();
  restart();
}

void OalcFrame::setIntervalMs(int ms) {
  ms = std::max(10, ms);
  if (ms == m_timer.interval()) return;
  m_timer.setInterval(ms);
  emit intervalMsChanged();
}

void OalcFrame::setCropWidth(int w) {
  if (w == m_cropWidth) return;
  m_cropWidth = w;
  emit cropChanged();
  recrop();
}

void OalcFrame::setCropHeight(int h) {
  if (h == m_cropHeight) return;
  m_cropHeight = h;
  emit cropChanged();
  recrop();
}

QString OalcFrame::path() const { return m_runtimeDir + QLatin1Char('/') + m_pluginId + QStringLiteral(".png"); }

void OalcFrame::restart() {
  m_shownMtime = QDateTime();
  if (m_pluginId.isEmpty()) {
    m_timer.stop();
    return;
  }
  m_timer.start();
  poll();
}

void OalcFrame::setStale(bool on) {
  if (on == m_stale) return;
  m_stale = on;
  emit staleChanged();
}

void OalcFrame::poll() {
  const QFileInfo info(path());
  if (!info.exists()) {
    setStale(true);
    return;
  }
  const QDateTime mtime = info.lastModified();
  setStale(isStale(mtime.toMSecsSinceEpoch(), QDateTime::currentMSecsSinceEpoch()));
  if (mtime == m_shownMtime) return;
  // The host rewrites the file in place, so a read can catch it half-written.
  // QImage rejects truncated PNGs; keep the current frame and retry next tick.
  QImage image;
  if (!image.load(info.filePath(), "PNG")) return;
  m_shownMtime = mtime;
  m_full = image;
  recrop();
}

qreal OalcFrame::dpr() const { return window() ? window()->effectiveDevicePixelRatio() : 1.0; }

void OalcFrame::recrop() {
  if (m_full.isNull()) return;
  m_shown = m_full.copy(centerCrop(m_full.size(), m_cropWidth, m_cropHeight));
  const qreal ratio = dpr();
  m_shown.setDevicePixelRatio(ratio);
  setImplicitSize(m_shown.width() / ratio, m_shown.height() / ratio);
  update();
}

void OalcFrame::paint(QPainter *painter) {
  if (m_shown.isNull()) return;
  const QSizeF size = m_shown.deviceIndependentSize();
  painter->drawImage(QPointF((width() - size.width()) / 2, (height() - size.height()) / 2), m_shown);
}
