// What every place of 我的规则 shares: the state of the rule, and an answer that is seen everywhere at once.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ends, standing, withAnswers } from '@/features/myRule/rule'
import { httpStatus } from '@/services/api'
import { MY_RULE_KEY, MY_RULE_STATE_KEY, WHY_KEY, answerRule, fetchMyRule, type AnswerCode, type MyRuleState, type WhyPayload } from '@/services/myRule'

/** The rule as it stands. Asked again now and then: the evening's look may come while the page is open. */
export function useMyRule() {
  const query = useQuery({ queryKey: MY_RULE_STATE_KEY, queryFn: ({ signal }) => fetchMyRule(signal), refetchInterval: 300_000 })
  // A backend without this part has no rule to speak of; any other failure may hide something and has to be said.
  const absent = query.isError && httpStatus(query.error) === 404
  return { ...query, state: query.data, failed: query.isError && !absent }
}

/** Says, or takes back (`code` null), why he did something. */
export function useAnswer() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ subject, code }: { subject: string; code: AnswerCode | null }) => answerRule(subject, code),
    onSuccess: ({ answers }, { subject }) => {
      client.setQueryData<MyRuleState>(MY_RULE_STATE_KEY, (state) => state && withAnswers(state, subject, answers))
      client.setQueriesData<WhyPayload>({ queryKey: WHY_KEY }, (why) => why && Object.fromEntries(Object.entries(why).map(([id, item]) => [id, item.subject === subject ? { ...item, answers, again: null, quiet: item.asks && ends(subject, standing({ answers })) ? 'on_purpose' as const : null } : item])))
      void client.invalidateQueries({ queryKey: MY_RULE_KEY })
    },
  })
}
