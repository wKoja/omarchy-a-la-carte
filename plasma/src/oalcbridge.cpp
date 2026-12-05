#include "oalcbridge.h"

#include <QDateTime>
#include <memory>
#include <unistd.h>

#include "logic.h"

using namespace oalc;

static QString defaultRuntimeDir() {
  QString base = qEnvironmentVariable("XDG_RUNTIME_DIR");
  if (base.isEmpty()) base = QStringLiteral("/run/user/%1").arg(getuid());
  return base + QStringLiteral("/oalc");
}

OalcBridge::OalcBridge(QObject *parent)
    : QObject(parent), m_runtimeDir(defaultRuntimeDir()), m_backoffMs(BackoffStartMs) {
  m_retry.setSingleShot(true);
  connect(&m_retry, &QTimer::timeout, this, &OalcBridge::connectWatch);
}

OalcBridge::~OalcBridge() {
  if (m_socket) {
    m_socket->disconnect(this);
    m_socket->abort();
  }
}

void OalcBridge::setPluginId(const QString &id) {
  if (id == m_pluginId) return;
  m_pluginId = id;
  emit pluginIdChanged();
  restartWatch();
}

void OalcBridge::setRuntimeDir(const QString &dir) {
  const QString value = dir.isEmpty() ? defaultRuntimeDir() : dir;
  if (value == m_runtimeDir) return;
  m_runtimeDir = value;
  emit runtimeDirChanged();
  restartWatch();
}

void OalcBridge::setWatch(bool on) {
  if (on == m_watch) return;
  m_watch = on;
  emit watchChanged();
  restartWatch();
}

QString OalcBridge::socketPath() const { return m_runtimeDir + QStringLiteral("/bridge.sock"); }

void OalcBridge::setConnected(bool on) {
  if (on == m_connected) return;
  m_connected = on;
  emit connectedChanged();
}

void OalcBridge::setTooltip(const QString &tooltip) {
  if (tooltip == m_tooltip) return;
  m_tooltip = tooltip;
  emit tooltipChanged();
}

void OalcBridge::restartWatch() {
  m_retry.stop();
  if (m_socket) {
    m_socket->disconnect(this);
    m_socket->abort();
    m_socket->deleteLater();
  }
  setConnected(false);
  m_backoffMs = BackoffStartMs;
  if (m_watch && !m_pluginId.isEmpty()) connectWatch();
}

void OalcBridge::connectWatch() {
  auto *sock = new QLocalSocket(this);
  m_socket = sock;
  connect(sock, &QLocalSocket::connected, this, [this, sock] {
    sock->write(watchRequest(m_pluginId));
    m_backoffMs = BackoffStartMs;
    setConnected(true);
  });
  connect(sock, &QLocalSocket::readyRead, this, &OalcBridge::readWatch);
  connect(sock, &QLocalSocket::disconnected, this, &OalcBridge::watchGone);
  connect(sock, &QLocalSocket::errorOccurred, this, &OalcBridge::watchGone);
  sock->connectToServer(socketPath());
}

void OalcBridge::readWatch() {
  if (!m_socket) return;
  while (m_socket->canReadLine()) {
    const auto state = parseStateLine(m_socket->readLine());
    if (!state) continue;
    const bool changed = state->text != m_text || state->cssClass != m_cssClass;
    m_text = state->text;
    m_cssClass = state->cssClass;
    if (changed) emit stateChanged();
    setTooltip(state->tooltip);
  }
}

// The host went away (or was never there): mark down and retry with backoff.
void OalcBridge::watchGone() {
  if (m_retry.isActive()) return;  // errorOccurred and disconnected both land here
  if (m_socket) {
    m_socket->disconnect(this);
    m_socket->deleteLater();
    m_socket = nullptr;
  }
  setConnected(false);
  if (!m_watch || m_pluginId.isEmpty()) return;
  m_retry.start(m_backoffMs);
  m_backoffMs = nextBackoffMs(m_backoffMs);
}

void OalcBridge::request(const QByteArray &line, std::function<void(const QByteArray &)> onReply) {
  auto *sock = new QLocalSocket(this);
  auto done = std::make_shared<bool>(false);
  auto finish = [sock, done] {
    if (*done) return;
    *done = true;
    sock->disconnect();
    sock->abort();
    sock->deleteLater();
  };
  connect(sock, &QLocalSocket::connected, sock, [sock, line] { sock->write(line); });
  connect(sock, &QLocalSocket::readyRead, sock, [sock, onReply, finish] {
    if (!sock->canReadLine()) return;
    const QByteArray reply = sock->readLine();
    if (onReply) onReply(reply);
    finish();
  });
  connect(sock, &QLocalSocket::errorOccurred, sock, [finish] { finish(); });
  // A wedged host must not leave the socket (or the widget) hanging.
  QTimer::singleShot(1000, sock, finish);
  sock->connectToServer(socketPath());
}

void OalcBridge::click(const QString &button, int screenX, const QString &screenName) {
  if (m_pluginId.isEmpty()) return;
  request(clickRequest(m_pluginId, button, screenX, screenName));
}

void OalcBridge::scroll(int delta) {
  if (m_pluginId.isEmpty() || delta == 0) return;
  request(scrollRequest(m_pluginId, delta));
}

void OalcBridge::fetchTooltip() {
  if (m_pluginId.isEmpty()) return;
  const qint64 now = QDateTime::currentMSecsSinceEpoch();
  if (m_tooltipAt && now - m_tooltipAt < 1000) return;
  m_tooltipAt = now;
  QPointer<OalcBridge> self(this);
  request(tooltipRequest(m_pluginId), [self](const QByteArray &reply) {
    if (!self) return;
    if (const auto tooltip = parseTooltipReply(reply)) self->setTooltip(*tooltip);
  });
}
