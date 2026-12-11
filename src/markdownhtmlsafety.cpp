// SPDX-License-Identifier: GPL-3.0-or-later
#include "markdownhtmlsafety.h"

#include <QHash>
#include <QRegularExpression>
#include <QStringList>
#include <QStringView>

#include <algorithm>
#include <vector>

namespace {

// A character to insert before index `pos` of the original text.
struct Edit
{
    qsizetype pos;
    QChar ch;
};

// An opening tag still waiting for its closing tag.
struct OpenTag
{
    QString name; // lower-cased
    qsizetype pos; // index of its '<'
};

// Elements that never take a closing tag.
const QStringList &voidElements()
{
    static const QStringList names = {
        QStringLiteral("area"),  QStringLiteral("base"),  QStringLiteral("br"),
        QStringLiteral("col"),   QStringLiteral("embed"), QStringLiteral("hr"),
        QStringLiteral("img"),   QStringLiteral("input"), QStringLiteral("link"),
        QStringLiteral("meta"),  QStringLiteral("param"), QStringLiteral("source"),
        QStringLiteral("track"), QStringLiteral("wbr"),
    };
    return names;
}

// Width of leading whitespace; tabs advance to the next multiple of 4.
int leadingIndent(QStringView line)
{
    int width = 0;
    for (const QChar c : line) {
        if (c == u' ')
            ++width;
        else if (c == u'\t')
            width += 4 - (width % 4);
        else
            break;
    }
    return width;
}

// Number of consecutive `fence` characters at the start of s.
qsizetype fenceRunLength(QStringView s, QChar fence)
{
    qsizetype n = 0;
    while (n < s.size() && s.at(n) == fence)
        ++n;
    return n;
}

// Marks every character that belongs to a fenced or indented code block.
// Block structure is approximated line by line: fences are matched by
// character and length; indented code needs a preceding blank line and an
// indent of 4 past the enclosing list item's content column, if any.
std::vector<bool> blockCodeMask(const QString &text)
{
    const qsizetype size = text.size();
    std::vector<bool> mask(static_cast<std::size_t>(size), false);
    auto markRange = [&mask](qsizetype begin, qsizetype end) {
        std::fill(mask.begin() + begin, mask.begin() + end, true);
    };
    static const QRegularExpression listMarker(
        QStringLiteral(R"(^[ \t]*([-*+]|\d{1,9}[.)])([ \t]+|$))"));

    bool inFence = false;
    QChar fenceChar;
    qsizetype fenceLen = 0;
    qsizetype fenceStart = 0;

    bool inIndented = false;
    qsizetype indentedStart = 0;
    qsizetype indentedEnd = 0;

    bool prevBlank = true; // document start behaves like a blank line
    int listContent = -1; // content column of the enclosing list item, if any

    qsizetype lineEnd = 0;
    for (qsizetype lineStart = 0; lineStart < size; lineStart = lineEnd + 1) {
        lineEnd = text.indexOf(QLatin1Char('\n'), lineStart);
        if (lineEnd < 0)
            lineEnd = size;
        const QStringView line = QStringView(text).sliced(lineStart, lineEnd - lineStart);
        const QStringView trimmed = line.trimmed();

        if (inFence) {
            // Closing fence: same character, at least as long, nothing else on the line.
            if (!trimmed.isEmpty() && trimmed.at(0) == fenceChar
                && fenceRunLength(trimmed, fenceChar) >= fenceLen
                && fenceRunLength(trimmed, fenceChar) == trimmed.size()) {
                markRange(fenceStart, lineEnd);
                inFence = false;
            }
            prevBlank = false;
            continue;
        }

        if (trimmed.isEmpty()) {
            prevBlank = true; // blank lines may sit inside an indented block
            continue;
        }

        const int indent = leadingIndent(line);
        const int threshold = (listContent >= 0 ? listContent : 0) + 4;

        if (inIndented) {
            if (indent >= threshold) {
                indentedEnd = lineEnd;
                continue;
            }
            markRange(indentedStart, indentedEnd);
            inIndented = false;
        }

        if (prevBlank && indent >= threshold) {
            inIndented = true;
            indentedStart = lineStart;
            indentedEnd = lineEnd;
            prevBlank = false;
            continue;
        }

        const QChar first = trimmed.at(0);
        if (first == u'`' || first == u'~') {
            const qsizetype run = fenceRunLength(trimmed, first);
            // A backtick info string cannot contain backticks (that would be a code span).
            if (run >= 3 && (first == u'~' || !trimmed.sliced(run).contains(u'`'))) {
                inFence = true;
                fenceChar = first;
                fenceLen = run;
                fenceStart = lineStart;
                prevBlank = false;
                continue;
            }
        }

        const QRegularExpressionMatch item = listMarker.match(line.toString());
        if (item.hasMatch()) {
            const qsizetype spaces = item.capturedLength(2);
            const int spacing = (spaces == 0 || spaces > 4) ? 1 : int(spaces);
            listContent = indent + int(item.capturedLength(1)) + spacing;
        } else if (indent == 0) {
            listContent = -1; // a column-0 paragraph or heading ends the list
        }
        prevBlank = false;
    }

    if (inFence)
        markRange(fenceStart, size);
    if (inIndented)
        markRange(indentedStart, indentedEnd);
    return mask;
}

QRegularExpressionMatch anchoredMatch(const QRegularExpression &re, const QString &text,
                                      qsizetype at)
{
    return re.match(text, at, QRegularExpression::NormalMatch,
                    QRegularExpression::AnchorAtOffsetMatchOption);
}

} // namespace

QString sanitizeUnclosedHtmlTags(const QString &markdown)
{
    const qsizetype size = markdown.size();
    const std::vector<bool> inBlockCode = blockCodeMask(markdown);

    // CommonMark autolinks: <scheme:...> and <local@domain>.
    static const QRegularExpression uriAutolink(
        QStringLiteral(R"(<[A-Za-z][A-Za-z0-9+.\-]{1,31}:[^\s<>]*>)"));
    static const QRegularExpression emailAutolink(QStringLiteral(
        R"(<[A-Za-z0-9.!#$%&'*+/=?^_`{|}~\-]+@[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*>)"));
    // Closing tag: </name >.
    static const QRegularExpression closeTag(QStringLiteral(R"(</([A-Za-z][A-Za-z0-9\-]*)\s*>)"));
    // Opening tag with well-formed attributes; group 3 is "/" for self-closing tags.
    static const QRegularExpression openTag(QStringLiteral(
        R"RX(<([A-Za-z][A-Za-z0-9\-]*)((?:\s+[A-Za-z_:][A-Za-z0-9_.:\-]*(?:\s*=\s*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?)*)\s*(/?)>)RX"));

    std::vector<Edit> edits;
    std::vector<OpenTag> open;

    // Ticks -> true once a search for a closing run of that length reached the
    // end of the document. Any later search for the same length fails too.
    QHash<qsizetype, bool> noCloserAfter;

    // Skips a construct that ends at `terminator` searching from `from`.
    // Returns false (nothing skipped) when it is unterminated.
    auto skipPast = [&markdown](qsizetype from, const QString &terminator, qsizetype &i) {
        const qsizetype at = markdown.indexOf(terminator, from);
        if (at < 0)
            return false;
        i = at + terminator.size();
        return true;
    };

    qsizetype i = 0;
    while (i < size) {
        if (inBlockCode[std::size_t(i)]) {
            ++i;
            continue;
        }
        const QChar c = markdown.at(i);

        // Backslash escapes the next character (e.g. "\<" or "\`").
        if (c == u'\\') {
            i += 2;
            continue;
        }

        // Code span: a run of N backticks closes at the next run of exactly N.
        if (c == u'`') {
            qsizetype run = 0;
            while (i + run < size && markdown.at(i + run) == u'`')
                ++run;
            if (!noCloserAfter.value(run, false)) {
                qsizetype end = -1;
                bool blocked = false;
                qsizetype j = i + run;
                while (j < size) {
                    if (inBlockCode[std::size_t(j)]) {
                        blocked = true;
                        break;
                    }
                    if (markdown.at(j) != u'`') {
                        ++j;
                        continue;
                    }
                    qsizetype m = 0;
                    while (j + m < size && markdown.at(j + m) == u'`')
                        ++m;
                    if (m == run) {
                        end = j + m;
                        break;
                    }
                    j += m;
                }
                if (end >= 0) {
                    i = end;
                    continue;
                }
                if (!blocked)
                    noCloserAfter.insert(run, true);
            }
            i += run; // no closer: the backticks are literal text
            continue;
        }

        if (c != u'<') {
            ++i;
            continue;
        }

        // Constructs that are valid HTML/Markdown and must stay as written.
        const QStringView rest = QStringView(markdown).sliced(i);
        if (rest.startsWith(QStringLiteral("<!--"))) {
            if (!skipPast(i + 4, QStringLiteral("-->"), i))
                ++i;
            continue;
        }
        if (rest.startsWith(QStringLiteral("<![CDATA["))) {
            if (!skipPast(i + 9, QStringLiteral("]]>"), i))
                ++i;
            continue;
        }
        if (rest.startsWith(QStringLiteral("<?"))) {
            if (!skipPast(i + 2, QStringLiteral("?>"), i))
                ++i;
            continue;
        }
        if (rest.startsWith(QStringLiteral("<!")) && rest.size() > 2 && rest.at(2).isLetter()) {
            if (!skipPast(i + 2, QStringLiteral(">"), i))
                ++i;
            continue;
        }
        const QRegularExpressionMatch uri = anchoredMatch(uriAutolink, markdown, i);
        const QRegularExpressionMatch email = anchoredMatch(emailAutolink, markdown, i);
        if (uri.hasMatch() || email.hasMatch()) {
            i = uri.hasMatch() ? uri.capturedEnd() : email.capturedEnd();
            continue;
        }

        const QRegularExpressionMatch close = anchoredMatch(closeTag, markdown, i);
        if (close.hasMatch()) {
            const QString name = close.captured(1).toLower();
            qsizetype k = qsizetype(open.size()) - 1;
            while (k >= 0 && open[std::size_t(k)].name != name)
                --k;
            if (k >= 0) {
                // Tags opened after the matched one can no longer close: escape them.
                for (qsizetype idx = k + 1; idx < qsizetype(open.size()); ++idx)
                    edits.push_back({open[std::size_t(idx)].pos, u'\\'});
                open.resize(std::size_t(k));
            } else {
                edits.push_back({i, u'\\'}); // stray closing tag
            }
            i = close.capturedEnd();
            continue;
        }

        const QRegularExpressionMatch tag = anchoredMatch(openTag, markdown, i);
        if (tag.hasMatch()) {
            const QString name = tag.captured(1).toLower();
            const bool selfClosing = !tag.captured(3).isEmpty();
            if (!selfClosing) {
                if (voidElements().contains(name))
                    edits.push_back({tag.capturedEnd() - 1, u'/'}); // "<br>" -> "<br/>"
                else
                    open.push_back({name, i});
            }
            i = tag.capturedEnd();
            continue;
        }

        ++i; // not markup (e.g. "a < b", "<123>"): Qt does not treat it as a tag
    }

    // Opening tags that were never closed.
    for (const OpenTag &t : open)
        edits.push_back({t.pos, u'\\'});

    if (edits.empty())
        return markdown;

    std::stable_sort(edits.begin(), edits.end(),
                     [](const Edit &a, const Edit &b) { return a.pos < b.pos; });
    QString out;
    out.reserve(size + qsizetype(edits.size()));
    qsizetype copied = 0;
    for (const Edit &e : edits) {
        out.append(QStringView(markdown).sliced(copied, e.pos - copied));
        out.append(e.ch);
        copied = e.pos;
    }
    out.append(QStringView(markdown).sliced(copied));
    return out;
}
