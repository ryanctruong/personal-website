import { motion, useReducedMotion } from 'motion/react'
import { ArrowRight, ArrowUpRight, Mail, Sheet, Sparkles } from 'lucide-react'

const FeaturedProject = () => {
    const reduceMotion = useReducedMotion()
    return (
    <article aria-labelledby="featured-project-title" className="min-w-0 overflow-hidden rounded-2xl border border-[#9DBEB7] bg-[#EEF0E9]">
        <div aria-hidden="true" className="px-5 pt-6 sm:px-6 sm:pt-8">
            <div className="overflow-hidden rounded-t-xl border border-b-0 border-[#9DBEB7] bg-[#F7F5EF]">
                <div className="flex items-center justify-between gap-3 border-b border-[#9DBEB7]/50 px-4 py-3 text-xs text-stone-600">
                    <span>Ghostbuster AI</span>
                    <Sparkles size={16} />
                </div>
                <div className="p-5 sm:p-6">
                    <p className="text-2xl font-bold italic text-black">Less tracking. More applying.</p>
                    <div className="mt-5 flex flex-wrap items-center gap-3 text-xs font-medium text-stone-700">
                        <span className="inline-flex items-center gap-2"><Mail size={16} />Gmail</span>
                        <ArrowRight size={14} className="text-stone-500" />
                        <span className="inline-flex items-center gap-2"><Sparkles size={16} />Gemini</span>
                        <ArrowRight size={14} className="text-stone-500" />
                        <span className="inline-flex items-center gap-2"><Sheet size={16} />Sheets</span>
                    </div>
                    <p className="mt-5 text-xs leading-relaxed text-stone-600">Application updates, automatically organized.</p>
                </div>
            </div>
        </div>
        <div className="border-t border-[#9DBEB7] bg-[#F7F5EF] p-5 sm:p-6">
            <p className="mb-2 text-sm font-medium text-stone-600">Featured project</p>
            <h2 id="featured-project-title" className="text-2xl font-semibold">Ghostbuster AI</h2>
            <p className="mt-3 max-w-prose text-sm leading-relaxed text-stone-600">An automated job application tracker that monitors Gmail, matches emails to companies, and uses Gemini to classify updates in Google Sheets. Runs on Cloud Run, with Neon Postgres saving progress so interrupted work can resume.</p>
            <ul aria-label="Project technologies" className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-xs font-medium text-stone-700">
                {['Python', 'Flask', 'Gemini', 'Cloud Run', 'Pub/Sub', 'Neon Postgres'].map((technology) => <li key={technology}>{technology}</li>)}
            </ul>
            <motion.a initial="rest" whileHover="active" whileFocus="active" href="https://github.com/ryanctruong/ghostbuster-ai" target="_blank" rel="noopener noreferrer" className="mt-4 inline-flex min-h-11 max-w-full items-center gap-2 rounded-sm py-2 text-sm font-semibold text-stone-900 underline decoration-[#9DBEB7] underline-offset-4 hover:decoration-[#E8412C] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#E8412C]">
                View source on GitHub
                <motion.span aria-hidden="true" className="inline-flex shrink-0 text-[#E8412C]"
                    variants={{ rest: { x: 0, y: 0 }, active: { x: reduceMotion ? 0 : 2, y: reduceMotion ? 0 : -2 } }}
                    transition={{ duration: reduceMotion ? 0 : 0.16, ease: 'easeOut' }}>
                    <ArrowUpRight size={16} />
                </motion.span>
            </motion.a>
        </div>
    </article>
    )
}

export default FeaturedProject
