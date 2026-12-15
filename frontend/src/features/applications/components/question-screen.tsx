import { BookOpen, ExternalLink } from "lucide-react";
import { inputLabelIsRedundant } from "@/features/applications/screens";
import type { AppQuestion } from "@/features/applications/types";
import { QuestionField } from "@/features/intake/components/question-field";
import type { Answers, AnswerValue, Question } from "@/features/intake/schema";

/** One screen of form questions: each group's prompt once, then its inputs. */
export function QuestionScreen({ screen, answers, errors, onAnswer }: {
  screen: AppQuestion[][];
  answers: Answers;
  errors: Record<string, string>;
  onAnswer: (fieldId: string, value: AnswerValue) => void;
}) {
  return (
    <>
      {screen.map((group, g) => {
        const first = group[0];
        const isIntro = Boolean(first?.standalone);
        // Inputs of a group tend to repeat one explanation under every box; it is said once.
        const shared = first?.group_prompt ? (first?.why_this_matters ?? "") : "";
        const introLink = isIntro ? first?.helper_link : null;
        // A lone Yes/No or select input labels itself with filler; the prompt is the question.
        const dropLabel = !isIntro && inputLabelIsRedundant(group);
        return (
          <div
            key={first.group_id || first.field_id}
            className={`space-y-4 ${g === screen.length - 1 ? "" : "pb-5"} ${g === 0 ? "" : "pt-5"}`}
          >
            {first.group_prompt && (
              <div className={isIntro ? "space-y-3 rounded-lg border border-primary/20 bg-primary/5 p-4" : "space-y-1"}>
                <p className={isIntro ? "text-lg font-medium text-foreground" : "text-base font-normal"}>
                  {first.group_prompt}
                </p>
                {shared && (
                  <p className={isIntro ? "text-sm leading-relaxed text-muted-foreground" : "text-xs text-muted-foreground"}>
                    {shared}
                  </p>
                )}
                {introLink && (
                  <a
                    href={introLink.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
                  >
                    <BookOpen className="size-4" aria-hidden="true" />
                    {introLink.text}
                    <ExternalLink className="size-3.5" aria-hidden="true" />
                  </a>
                )}
              </div>
            )}
            {group.map((question, i) => {
              const repeated = question.why_this_matters === shared || question.why_this_matters === group[i - 1]?.why_this_matters;
              const cleaned = {
                ...question,
                why_this_matters: repeated ? "" : question.why_this_matters,
                helper_link: isIntro ? undefined : question.helper_link ?? undefined,
                text: dropLabel ? "" : question.text,
              };
              return (
                <QuestionField
                  key={question.field_id}
                  question={cleaned as Question}
                  value={answers[question.field_id] ?? null}
                  name=""
                  error={errors[question.field_id]}
                  onChange={(v) => onAnswer(question.field_id, v)}
                />
              );
            })}
          </div>
        );
      })}
    </>
  );
}
