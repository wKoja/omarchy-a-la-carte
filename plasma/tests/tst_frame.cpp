#include <QFile>
#include <QImage>
#include <QTemporaryDir>
#include <QtTest>

#include "oalcframe.h"

class TestFrame : public QObject {
  Q_OBJECT
  QTemporaryDir dir;
  QString png(const QString &id) const { return dir.path() + "/" + id + ".png"; }

  void writeFrame(const QString &id, int w, int h) {
    QImage img(w, h, QImage::Format_ARGB32);
    img.fill(Qt::red);
    QVERIFY(img.save(png(id)));
  }
  void setAge(const QString &id, int seconds) {
    QFile f(png(id));
    QVERIFY(f.open(QIODevice::ReadWrite));
    QVERIFY(f.setFileTime(QDateTime::currentDateTime().addSecs(-seconds), QFileDevice::FileModificationTime));
  }

private slots:
  void loadsAndCrops() {
    writeFrame("acme.cat", 72, 72);
    OalcFrame frame;
    frame.setRuntimeDir(dir.path());
    frame.setIntervalMs(10);
    frame.setCropWidth(36);
    frame.setCropHeight(36);
    frame.setPluginId("acme.cat");
    QTRY_COMPARE(frame.implicitWidth(), 36.0);
    QCOMPARE(frame.implicitHeight(), 36.0);
    QVERIFY(!frame.stale());
  }

  void zeroCropKeepsWidth() {
    writeFrame("acme.wide", 80, 40);
    OalcFrame frame;
    frame.setRuntimeDir(dir.path());
    frame.setIntervalMs(10);
    frame.setCropHeight(36);
    frame.setPluginId("acme.wide");
    QTRY_COMPARE(frame.implicitWidth(), 80.0);
    QCOMPARE(frame.implicitHeight(), 36.0);
  }

  void staleWhenOld() {
    writeFrame("acme.old", 10, 10);
    setAge("acme.old", 4);
    OalcFrame frame;
    frame.setRuntimeDir(dir.path());
    frame.setIntervalMs(10);
    frame.setPluginId("acme.old");
    QTRY_COMPARE(frame.implicitWidth(), 10.0);
    QVERIFY(frame.stale());
  }

  void missingFileIsStale() {
    OalcFrame frame;
    frame.setRuntimeDir(dir.path());
    frame.setIntervalMs(10);
    frame.setPluginId("acme.none");
    QTest::qWait(50);
    QVERIFY(frame.stale());
    QCOMPARE(frame.implicitWidth(), 0.0);
  }

  void keepsLastFrameOnTruncatedPng() {
    writeFrame("acme.cut", 72, 72);
    OalcFrame frame;
    frame.setRuntimeDir(dir.path());
    frame.setIntervalMs(10);
    frame.setCropWidth(36);
    frame.setCropHeight(36);
    frame.setPluginId("acme.cut");
    QTRY_COMPARE(frame.implicitWidth(), 36.0);
    QFile f(png("acme.cut"));
    QVERIFY(f.open(QIODevice::ReadOnly));
    QByteArray half = f.readAll().left(40);
    f.close();
    QTest::qWait(20);
    QVERIFY(f.open(QIODevice::WriteOnly | QIODevice::Truncate));
    f.write(half);
    f.close();
    QTest::qWait(100);
    QCOMPARE(frame.implicitWidth(), 36.0);
  }
};

QTEST_MAIN(TestFrame)
#include "tst_frame.moc"
