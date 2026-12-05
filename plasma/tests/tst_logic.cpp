#include <QJsonDocument>
#include <QJsonObject>
#include <QtTest>

#include "logic.h"

using namespace oalc;

static QJsonObject parsed(const QByteArray &line) {
  return QJsonDocument::fromJson(line.trimmed()).object();
}

class TestLogic : public QObject {
  Q_OBJECT
private slots:
  void parsesStateLine() {
    auto s = parseStateLine(R"({"id":"a","text":"23°","tooltip":"t","class":"active"})");
    QVERIFY(s.has_value());
    QCOMPARE(s->text, QStringLiteral("23°"));
    QCOMPARE(s->tooltip, QStringLiteral("t"));
    QCOMPARE(s->cssClass, QStringLiteral("active"));
  }
  void rejectsBadStateLines() {
    QVERIFY(!parseStateLine("nope").has_value());
    QVERIFY(!parseStateLine("[1]").has_value());
  }
  void centerCrops() {
    QCOMPARE(centerCrop({72, 72}, 36, 36), QRect(18, 18, 36, 36));
    QCOMPARE(centerCrop({80, 40}, 0, 36), QRect(0, 2, 80, 36));
    QCOMPARE(centerCrop({20, 20}, 36, 36), QRect(0, 0, 20, 20));
  }
  void staleIsStrictlyOlderThanThreeSeconds() {
    QCOMPARE(StaleMs, qint64(3000));
    QVERIFY(isStale(1000, 4001));
    QVERIFY(!isStale(1000, 4000));
  }
  void buildsRequests() {
    QByteArray click = clickRequest("x", "left", 120, "eDP-1");
    QVERIFY(click.endsWith('\n'));
    QCOMPARE(parsed(click), QJsonObject({{"op", "click"}, {"id", "x"}, {"button", "left"}, {"x", 120}, {"monitor", "eDP-1"}}));
    QCOMPARE(parsed(scrollRequest("x", -120)), QJsonObject({{"op", "scroll"}, {"id", "x"}, {"delta", -120}}));
    QCOMPARE(parsed(watchRequest("x")), QJsonObject({{"op", "watch"}, {"id", "x"}}));
    QCOMPARE(parsed(tooltipRequest("x")), QJsonObject({{"op", "tooltip"}, {"id", "x"}}));
    QVERIFY(watchRequest("x").endsWith('\n') && scrollRequest("x", 1).endsWith('\n'));
  }
  void parsesTooltipReply() {
    QCOMPARE(parseTooltipReply(R"({"tooltip":"hi"})").value_or("?"), QStringLiteral("hi"));
    QVERIFY(!parseTooltipReply("junk").has_value());
  }
  void backsOffLikeTheWaybarBridge() {
    QCOMPARE(BackoffStartMs, 500);
    QList<int> seen;
    int ms = BackoffStartMs;
    for (int i = 0; i < 5; ++i) seen << (ms = nextBackoffMs(ms));
    QCOMPARE(seen, QList<int>({1000, 2000, 4000, 5000, 5000}));
    QCOMPARE(WheelStep, 120);
  }
};

QTEST_GUILESS_MAIN(TestLogic)
#include "tst_logic.moc"
