// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QString>

// Prepares Markdown source for QTextDocument::setMarkdown().
//
// Qt's importer counts every "<letter" in a raw-HTML token as an opened tag and
// only "/>" or "</" as a closing one. An unclosed placeholder such as "<version>"
// therefore keeps the counter above zero and buffers all following text, so it
// disappears from the preview and exports. This function:
//   - escapes stray closing tags and opening tags that are never closed
//     ("<version>" becomes "\<version>", which renders literally);
//   - rewrites void elements without a trailing slash ("<br>" -> "<br/>");
// and leaves untouched: balanced tags, self-closing tags, autolinks, HTML
// comments/declarations/processing instructions/CDATA, backslash-escaped "\<",
// and anything inside fenced code blocks, indented code blocks, or code spans.
// Only "\" and "/" are inserted, so the line structure is unchanged.
QString sanitizeUnclosedHtmlTags(const QString &markdown);
