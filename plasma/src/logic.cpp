#include "logic.h"

#include <QJsonDocument>
#include <QJsonObject>
#include <algorithm>

namespace oalc {

static std::optional<QJsonObject> object(QByteArrayView line) {
  QJsonParseError error{};
  const QJsonDocument doc = QJsonDocument::fromJson(line.toByteArray().trimmed(), &error);
  if (error.error != QJsonParseError::NoError || !doc.isObject()) return std::nullopt;
  return doc.object();
}

static QByteArray line(const QJsonObject &obj) {
  return QJsonDocument(obj).toJson(QJsonDocument::Compact) + '\n';
}

std::optional<WidgetState> parseStateLine(QByteArrayView text) {
  const auto obj = object(text);
  if (!obj) return std::nullopt;
  return WidgetState{obj->value("text").toString(), obj->value("tooltip").toString(), obj->value("class").toString()};
}

QRect centerCrop(QSize image, int width, int height) {
  const int w = image.width(), h = image.height();
  const int cw = width > 0 && width < w ? width : w;
  const int ch = height > 0 && height < h ? height : h;
  return QRect((w - cw) / 2, (h - ch) / 2, cw, ch);
}

bool isStale(qint64 mtimeMs, qint64 nowMs) { return nowMs - mtimeMs > StaleMs; }

QByteArray watchRequest(const QString &id) { return line({{"op", "watch"}, {"id", id}}); }

QByteArray clickRequest(const QString &id, const QString &button, int x, const QString &monitor) {
  return line({{"op", "click"}, {"id", id}, {"button", button}, {"x", x}, {"monitor", monitor}});
}

QByteArray scrollRequest(const QString &id, int delta) { return line({{"op", "scroll"}, {"id", id}, {"delta", delta}}); }

QByteArray tooltipRequest(const QString &id) { return line({{"op", "tooltip"}, {"id", id}}); }

std::optional<QString> parseTooltipReply(QByteArrayView text) {
  const auto obj = object(text);
  if (!obj || !obj->contains("tooltip")) return std::nullopt;
  return obj->value("tooltip").toString();
}

int nextBackoffMs(int currentMs) { return std::min(currentMs * 2, BackoffMaxMs); }

}  // namespace oalc
