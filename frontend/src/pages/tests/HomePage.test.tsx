import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { Membership, RecurringIssues, TabCounts } from '../../api/types'
import { sessionStore } from '../../session/store'
import { jordanMarketer, jsonResponse, maya, samLendFinder, sessionFor } from '../../tests/fixtures'
import HomePage from '../HomePage'

const ISSUES: RecurringIssues = {
  days: 30,
  total: 5,
  by_rule: [
    { rule_code: 'RATE_NEEDS_APR', title: 'Rate shown without APR', count: 3 },
    { rule_code: 'NO_GUARANTEE', title: 'Promises approval', count: 2 },
  ],
  by_partner: [{ affiliate_id: 1, name: 'LendFinder', count: 2 }],
}

/** A fake API: counts by query string (anything else: zeros), and the recurring issues. */
function stubApi(counts: Record<string, TabCounts | number>, issues: RecurringIssues | number = ISSUES) {
  const fetchMock = vi.fn((url: string) => {
    if (url.startsWith('/api/insights/recurring-issues')) {
      return Promise.resolve(typeof issues === 'number' ? jsonResponse({ detail: 'Down', code: 'x' }, issues) : jsonResponse(issues))
    }
    const query = url.split('?')[1] ?? ''
    const answer = counts[query] ?? { needs_review: 0, waiting: 0, done: 0 }
    return Promise.resolve(typeof answer === 'number' ? jsonResponse({ detail: 'Down', code: 'x' }, answer) : jsonResponse(answer))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderHome(who: Membership) {
  sessionStore.signIn(sessionFor(who))
  return render(
    <MemoryRouter initialEntries={['/home']}>
      <Routes>
        <Route path="/home" element={<HomePage />} />
      </Routes>
    </MemoryRouter>,
  )
}

const card = (title: string) => screen.getByRole('region', { name: title })
const counts = (needs_review: number, waiting: number): TabCounts => ({ needs_review, waiting, done: 9 })

describe('HomePage', () => {
  it("reviewers see what's late, what's launching, what changed and what's waiting, each opening its list", async () => {
    stubApi({
      'due=overdue': counts(1, 1),
      'due=next_3_days': counts(2, 1),
      'updated=true': counts(1, 0),
      '': counts(4, 2),
    })
    renderHome(maya)

    expect(screen.getByRole('heading', { level: 1, name: 'Your review work' })).toBeInTheDocument()
    // Due-date cards count both tabs; each part opens exactly its own list.
    expect(await screen.findByRole('link', { name: 'Overdue: 1 to review' })).toHaveAttribute('href', '/submissions?due=overdue&tab=needs_review')
    expect(screen.getByRole('link', { name: 'Overdue: 1 waiting on changes' })).toHaveAttribute('href', '/submissions?due=overdue&tab=waiting')
    expect(card('Overdue')).toHaveTextContent('2')
    expect(screen.getByRole('link', { name: 'Launching in 3 days, not approved: 2 to review' })).toHaveAttribute(
      'href',
      '/submissions?due=next_3_days&tab=needs_review',
    )
    expect(screen.getByRole('link', { name: 'Updated since you reviewed: 1' })).toHaveAttribute('href', '/submissions?tab=needs_review&updated=1')
    expect(screen.getByRole('link', { name: 'To review: 4' })).toHaveAttribute('href', '/submissions?tab=needs_review')
    expect(screen.queryByRole('link', { name: 'Submit new copy' })).not.toBeInTheDocument()
  })

  it('shows recurring issues by rule and by partner, a partner opening its submissions', async () => {
    stubApi({})
    renderHome(maya)

    const issues = card('Recurring issues · last 30 days')
    expect(await within(issues).findByText('Rate shown without APR')).toBeInTheDocument()
    expect(within(issues).getByRole('link', { name: 'LendFinder' })).toHaveAttribute('href', '/submissions?affiliate_id=1')
    expect(issues).toHaveTextContent('5 confirmed in all, internal submissions included')
  })

  it('says when nothing was confirmed in the period', async () => {
    stubApi({}, { days: 30, total: 0, by_rule: [], by_partner: [] })
    renderHome(maya)
    expect(await screen.findByText('No confirmed issues in the last 30 days.')).toBeInTheDocument()
  })

  it('a part with nothing in it is not a link', async () => {
    stubApi({ 'due=overdue': counts(0, 2) })
    renderHome(maya)

    expect(await screen.findByRole('link', { name: 'Overdue: 2 waiting on changes' })).toBeInTheDocument()
    expect(within(card('Overdue')).getByText('0 to review')).not.toHaveAttribute('href')
    expect(within(card('Overdue')).getAllByRole('link')).toHaveLength(1)
  })

  it('a card with nothing in it is not a link', async () => {
    stubApi({})
    renderHome(maya)

    expect(await within(card('Overdue')).findByText('Nothing here')).toBeInTheDocument()
    expect(within(card('Overdue')).queryByRole('link')).not.toBeInTheDocument()
  })

  it('a card that fails to load offers a retry; the others still show', async () => {
    let fail = true
    const fetchMock = stubApi({ '': counts(4, 2) })
    const answer = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation((url: string) =>
      url === '/api/submissions/counts?due=overdue' && fail ? Promise.resolve(jsonResponse({ detail: 'Down', code: 'x' }, 500)) : answer(url),
    )
    renderHome(maya)

    const overdue = card('Overdue')
    expect(await within(overdue).findByRole('alert')).toHaveTextContent("Couldn't load.")
    expect(await screen.findByRole('link', { name: 'To review: 4' })).toBeInTheDocument()

    fail = false
    await userEvent.click(within(overdue).getByRole('button', { name: 'Try again' }))
    expect(await within(overdue).findByText('Nothing here')).toBeInTheDocument()
  })

  it('marketers see their own work: what needs changes, what is in review, what launches soon', async () => {
    const fetchMock = stubApi({ 'mine=true': counts(2, 1), 'due=next_3_days&mine=true': counts(1, 1) })
    renderHome(jordanMarketer)

    expect(await screen.findByRole('link', { name: 'Needs your changes: 1' })).toHaveAttribute('href', '/submissions?tab=waiting')
    expect(screen.getByRole('link', { name: 'In review: 2' })).toHaveAttribute('href', '/submissions?tab=needs_review')
    expect(await screen.findByRole('link', { name: 'Launching in 3 days, not approved: 1 needs your changes' })).toHaveAttribute(
      'href',
      '/submissions?due=next_3_days&tab=waiting',
    )
    expect(screen.getByRole('link', { name: 'Launching in 3 days, not approved: 1 in review' })).toHaveAttribute('href', '/submissions?due=next_3_days&tab=needs_review')
    expect(screen.getByRole('link', { name: 'Submit new copy' })).toHaveAttribute('href', '/submissions/new')
    expect(screen.queryByRole('region', { name: /Recurring issues/ })).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.map(([url]) => url).filter((u) => u.includes('insights'))).toEqual([])
  })

  it("a partner's cards cover all of the partner's work, as its list does", async () => {
    stubApi({ '': counts(0, 3) })
    renderHome(samLendFinder)

    expect(screen.getByRole('heading', { level: 1, name: 'LendFinder submissions' })).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Needs your changes: 3' })).toHaveAttribute('href', '/submissions?tab=waiting')
  })
})
