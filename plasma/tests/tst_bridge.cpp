#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QtTest>

#include "logic.h"
#include "oalcbridge.h"

class TestBridge : public QObject {
  Q_OBJECT
  QTemporaryDir dir;
  QString sockPath() const { return dir.path() + "/bridge.sock"; }

  QLocalSocket *accept(QLocalServer &server) {
    if (!QTest::qWaitFor([&] { return server.hasPendingConnections(); }, 3000)) return nullptr;
    return server.nextPendingConnection();
  }
  static QByteArray readLine(QLocalSocket *conn) {
    if (!QTest::qWaitFor([&] { return conn->canReadLine(); }, 3000)) return {};
    return conn->readLine();
  }

private slots:
  void watchUpdatesText() {
    QLocalServer server;
    QVERIFY(server.listen(sockPath()));
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path());
    bridge.setPluginId("acme.weather");
    bridge.setWatch(true);
    QLocalSocket *conn = accept(server);
    QVERIFY(conn);
    QCOMPARE(readLine(conn), oalc::watchRequest("acme.weather"));
    conn->write(R"({"id":"acme.weather","text":"23°","tooltip":"t","class":"active"})" "\n");
    QTRY_COMPARE(bridge.text(), QStringLiteral("23°"));
    QCOMPARE(bridge.tooltip(), QStringLiteral("t"));
    QCOMPARE(bridge.cssClass(), QStringLiteral("active"));
    QVERIFY(bridge.connected());
  }

  void reconnectsAfterServerRestart() {
    auto server = std::make_unique<QLocalServer>();
    QVERIFY(server->listen(sockPath()));
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path());
    bridge.setPluginId("acme.weather");
    bridge.setWatch(true);
    QLocalSocket *conn = accept(*server);
    QVERIFY(conn);
    QTRY_VERIFY(bridge.connected());
    conn->abort();
    server.reset();
    QTRY_VERIFY(!bridge.connected());
    server = std::make_unique<QLocalServer>();
    QLocalServer::removeServer(sockPath());
    QVERIFY(server->listen(sockPath()));
    QTRY_VERIFY_WITH_TIMEOUT(bridge.connected(), 3000);
  }

  void clickSendsPosition() {
    QLocalServer server;
    QVERIFY(server.listen(sockPath()));
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path());
    bridge.setPluginId("acme.weather");
    bridge.click("left", 120, "eDP-1");
    QLocalSocket *conn = accept(server);
    QVERIFY(conn);
    QCOMPARE(readLine(conn), oalc::clickRequest("acme.weather", "left", 120, "eDP-1"));
    conn->write("{\"ok\":true}\n");
    conn->flush();
  }

  void scrollSendsDelta() {
    QLocalServer server;
    QVERIFY(server.listen(sockPath()));
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path());
    bridge.setPluginId("acme.weather");
    bridge.scroll(-120);
    QLocalSocket *conn = accept(server);
    QVERIFY(conn);
    QCOMPARE(readLine(conn), oalc::scrollRequest("acme.weather", -120));
  }

  void fetchTooltipUpdatesAndCaches() {
    QLocalServer server;
    QVERIFY(server.listen(sockPath()));
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path());
    bridge.setPluginId("acme.cat");
    bridge.fetchTooltip();
    QLocalSocket *conn = accept(server);
    QVERIFY(conn);
    QCOMPARE(readLine(conn), oalc::tooltipRequest("acme.cat"));
    conn->write("{\"tooltip\":\"meow\"}\n");
    QTRY_COMPARE(bridge.tooltip(), QStringLiteral("meow"));
    bridge.fetchTooltip();  // within 1 s: cached, no new request
    QTest::qWait(200);
    QVERIFY(!server.hasPendingConnections());
  }

  void noWatchWhenDisabled() {
    QLocalServer server;
    QVERIFY(server.listen(sockPath()));
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path());
    bridge.setPluginId("acme.weather");
    QTest::qWait(300);
    QVERIFY(!server.hasPendingConnections());
    QVERIFY(!bridge.connected());
  }

  void missingHostDoesNotBlock() {
    OalcBridge bridge;
    bridge.setRuntimeDir(dir.path() + "/nowhere");
    bridge.setPluginId("acme.weather");
    QElapsedTimer t;
    t.start();
    bridge.click("left", 1, "eDP-1");
    bridge.setWatch(true);
    QVERIFY(t.elapsed() < 100);
    QTest::qWait(100);
    QVERIFY(!bridge.connected());
  }
};

QTEST_GUILESS_MAIN(TestBridge)
#include "tst_bridge.moc"
