import ReactMarkdown, { type Components } from "react-markdown"
import remarkGfm from "remark-gfm"
import { Citation } from "@/components/chat/Citation"
import { hideUnfinishedLink, unwrapCitations } from "@/lib/citations"

/* Defined once: a new component map would remount every link on each streamed word. */
const COMPONENTS: Components = {
    a: ({ href, children }) => <Citation href={href}>{children}</Citation>,
    table: ({ children }) => (
        <div className="overflow-x-auto">
            <table>{children}</table>
        </div>
    ),
}
const PLUGINS = [remarkGfm]

/** The model's markdown. Its typography is the `.answer` styles in index.css. */
export function AnswerText({ content, isStreaming = false }: { content: string; isStreaming?: boolean }) {
    const markdown = unwrapCitations(isStreaming ? hideUnfinishedLink(content) : content)
    return (
        <div className="answer" data-streaming={isStreaming || undefined}>
            <ReactMarkdown remarkPlugins={PLUGINS} components={COMPONENTS}>
                {markdown}
            </ReactMarkdown>
        </div>
    )
}
