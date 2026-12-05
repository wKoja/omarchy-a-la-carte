// OalcBridge: one oalc widget's link to the host's bridge socket.
// With `watch` on (text route) it holds a "watch" connection and mirrors the
// widget's text, tooltip and class, reconnecting with backoff while the host
// is down. Clicks, scrolls and tooltip queries use short-lived connections.
// Nothing here blocks the GUI thread.
#pragma once

#include <QLocalSocket>
#include <QObject>
#include <QPointer>
#include <QTimer>
#include <QtQml/qqmlregistration.h>
#include <functional>

class OalcBridge : public QObject {
  Q_OBJECT
  QML_ELEMENT
  Q_PROPERTY(QString pluginId READ pluginId WRITE setPluginId NOTIFY pluginIdChanged)
  Q_PROPERTY(QString runtimeDir READ runtimeDir WRITE setRuntimeDir NOTIFY runtimeDirChanged)
  Q_PROPERTY(bool watch READ watch WRITE setWatch NOTIFY watchChanged)
  Q_PROPERTY(QString text READ text NOTIFY stateChanged)
  Q_PROPERTY(QString cssClass READ cssClass NOTIFY stateChanged)
  Q_PROPERTY(QString tooltip READ tooltip NOTIFY tooltipChanged)
  Q_PROPERTY(bool connected READ connected NOTIFY connectedChanged)

public:
  explicit OalcBridge(QObject *parent = nullptr);
  ~OalcBridge() override;

  QString pluginId() const { return m_pluginId; }
  void setPluginId(const QString &id);
  QString runtimeDir() const { return m_runtimeDir; }
  void setRuntimeDir(const QString &dir);
  bool watch() const { return m_watch; }
  void setWatch(bool on);
  QString text() const { return m_text; }
  QString cssClass() const { return m_cssClass; }
  QString tooltip() const { return m_tooltip; }
  bool connected() const { return m_connected; }

  Q_INVOKABLE void click(const QString &button, int screenX, const QString &screenName);
  Q_INVOKABLE void scroll(int delta);
  // Ask the host for the tooltip (pixel route); repeat calls within 1 s are no-ops.
  Q_INVOKABLE void fetchTooltip();

signals:
  void pluginIdChanged();
  void runtimeDirChanged();
  void watchChanged();
  void stateChanged();
  void tooltipChanged();
  void connectedChanged();

private:
  QString socketPath() const;
  void restartWatch();
  void connectWatch();
  void watchGone();
  void readWatch();
  void setConnected(bool on);
  void setTooltip(const QString &tooltip);
  void request(const QByteArray &line, std::function<void(const QByteArray &)> onReply = {});

  QString m_pluginId;
  QString m_runtimeDir;
  bool m_watch = false;
  QString m_text;
  QString m_cssClass;
  QString m_tooltip;
  bool m_connected = false;
  QPointer<QLocalSocket> m_socket;
  QTimer m_retry;
  int m_backoffMs;
  qint64 m_tooltipAt = 0;
};
