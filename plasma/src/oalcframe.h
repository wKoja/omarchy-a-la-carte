// OalcFrame: shows the frames the host grabs of a pixel-route widget
// ($runtimeDir/<pluginId>.png). Polls the file's mtime every intervalMs,
// decodes only when it changed, keeps the last good frame when a read catches
// a half-written file, and paints it center-cropped at 1:1, never scaled.
#pragma once

#include <QDateTime>
#include <QImage>
#include <QQuickPaintedItem>
#include <QTimer>
#include <QtQml/qqmlregistration.h>

class OalcFrame : public QQuickPaintedItem {
  Q_OBJECT
  QML_ELEMENT
  Q_PROPERTY(QString pluginId READ pluginId WRITE setPluginId NOTIFY pluginIdChanged)
  Q_PROPERTY(QString runtimeDir READ runtimeDir WRITE setRuntimeDir NOTIFY runtimeDirChanged)
  Q_PROPERTY(int intervalMs READ intervalMs WRITE setIntervalMs NOTIFY intervalMsChanged)
  Q_PROPERTY(int cropWidth READ cropWidth WRITE setCropWidth NOTIFY cropChanged)
  Q_PROPERTY(int cropHeight READ cropHeight WRITE setCropHeight NOTIFY cropChanged)
  Q_PROPERTY(bool stale READ stale NOTIFY staleChanged)

public:
  explicit OalcFrame(QQuickItem *parent = nullptr);

  QString pluginId() const { return m_pluginId; }
  void setPluginId(const QString &id);
  QString runtimeDir() const { return m_runtimeDir; }
  void setRuntimeDir(const QString &dir);
  int intervalMs() const { return m_timer.interval(); }
  void setIntervalMs(int ms);
  int cropWidth() const { return m_cropWidth; }
  void setCropWidth(int w);
  int cropHeight() const { return m_cropHeight; }
  void setCropHeight(int h);
  bool stale() const { return m_stale; }

  void paint(QPainter *painter) override;

signals:
  void pluginIdChanged();
  void runtimeDirChanged();
  void intervalMsChanged();
  void cropChanged();
  void staleChanged();

private:
  QString path() const;
  void restart();
  void poll();
  void recrop();
  void setStale(bool on);
  qreal dpr() const;

  QString m_pluginId;
  QString m_runtimeDir;
  int m_cropWidth = 0;
  int m_cropHeight = 0;
  bool m_stale = true;
  QTimer m_timer;
  QDateTime m_shownMtime;
  QImage m_full;
  QImage m_shown;
};
