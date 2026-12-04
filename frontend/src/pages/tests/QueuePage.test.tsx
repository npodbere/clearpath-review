import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { Membership, SubmissionSummary, TabCounts } from '../../api/types'
import { sessionStore } from '../../session/store'
import { jordanReviewer, jsonResponse, maya, samLendFinder, sessionFor } from '../../tests/fixtures'
import QueuePage from '../QueuePage'

const priya: Membership = { membership_id: 3, user_id: 3, name: 'Priya Shah', role: 'marketer', affiliate: null, description: '' }

function row(overrides: Partial<SubmissionSummary> = {}): SubmissionSummary {
  return {
    id: 7,
    title: 'Spring debt email',
    product: 'personal_loan',
    channel: 'email',
    status: 'in_review',
    launch_date: '2026-12-01',
    overdue: true,
    affiliate: { id: 1, name: 'LendFinder' },
    submitted_by: { id: 5, name: 'Sam Ortiz' },
    current_version_no: 1,
    open_flags: 2,
    accepted_flags: 0,
    total_flags: 3,
    updated_at: '2026-12-03T18:00:00Z',
    yours: false,
    updated_since_you_reviewed: false,
    ...overrides,
  }
}

function Url() {
  const location = useLocation()
  return <output aria-label="url">{location.pathname + location.search}</output>
}

/** A fake API: the list and the counts, recording every URL asked for. */
const PARTNERS = [
  { id: 1, name: 'LendFinder' },
  { id: 2, name: 'RateScout' },
]

function stubApi(rows: SubmissionSummary[] = [row()], counts: TabCounts = { needs_review: 1, waiting: 0, done: 0 }) {
  const fetchMock = vi.fn((url: string) => {
    if (url === '/api/affiliates') return Promise.resolve(jsonResponse(PARTNERS))
    return Promise.resolve(url.startsWith('/api/submissions/counts') ? jsonResponse(counts) : jsonResponse(rows))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function urls(fetchMock: ReturnType<typeof stubApi>) {
  return fetchMock.mock.calls.map(([url]) => url)
}

function renderQueue(who: Membership, path = '/submissions') {
  sessionStore.signIn(sessionFor(who))
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route
          path="/submissions"
          element={
            <>
              <QueuePage />
              <Url />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  )
}

describe('QueuePage', () => {
  it('reviewers start on "Needs review", with counts on the tabs', async () => {
    const fetchMock = stubApi(undefined, { needs_review: 4, waiting: 2, done: 7 })
    renderQueue(maya)

    expect(await screen.findByRole('link', { name: 'Spring debt email' })).toHaveAttribute('href', '/submissions/7')
    const tabs = within(screen.getByRole('tablist', { name: 'Status' }))
    expect(tabs.getByRole('tab', { name: /Needs review\s*4/ })).toHaveAttribute('aria-selected', 'true')
    expect(tabs.getByRole('tab', { name: /Waiting on submitter\s*2/ })).toHaveAttribute('aria-selected', 'false')
    expect(screen.getByRole('tabpanel', { name: /Needs review/ })).toContainElement(screen.getByRole('table'))
    expect(urls(fetchMock)).toContain('/api/submissions?tab=needs_review')
    expect(within(screen.getByRole('table')).getByText('Overdue')).toBeInTheDocument()
  })

  it('reads its filters from the URL and sends them to the server', async () => {
    const fetchMock = stubApi()
    renderQueue(maya, '/submissions?tab=done&due=overdue&product=credit_card&channel=email&affiliate_id=1')

    await screen.findByRole('link', { name: 'Spring debt email' })
    expect(urls(fetchMock)).toEqual(
      expect.arrayContaining([
        '/api/submissions/counts?due=overdue&product=credit_card&channel=email&affiliate_id=1',
        '/api/submissions?due=overdue&product=credit_card&channel=email&affiliate_id=1&tab=done',
      ]),
    )
    expect(screen.getByLabelText('Product')).toHaveValue('credit_card')
  })

  it('puts a changed filter in the URL, so back and shared links work', async () => {
    const fetchMock = stubApi()
    renderQueue(maya)
    await screen.findByRole('link', { name: 'Spring debt email' })

    await userEvent.selectOptions(screen.getByLabelText('Launch'), 'next_3_days')
    expect(screen.getByLabelText('url')).toHaveTextContent('/submissions?due=next_3_days')
    expect(urls(fetchMock)).toContain('/api/submissions?due=next_3_days&tab=needs_review')

    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByLabelText('url')).toHaveTextContent(/^\/submissions$/)
  })

  it('ignores filter values it does not recognize instead of failing', async () => {
    const fetchMock = stubApi()
    renderQueue(maya, '/submissions?tab=inbox&due=yesterday&product=crypto')
    await screen.findByRole('link', { name: 'Spring debt email' })
    expect(urls(fetchMock)).toContain('/api/submissions?tab=needs_review')
  })

  it('marks what changed since the reviewer last looked', async () => {
    stubApi([row({ updated_since_you_reviewed: true })])
    renderQueue(maya)
    const table = await screen.findByRole('table') // the marker, not the filter checkbox's label
    expect(within(table).getByText('Updated since you reviewed')).toBeInTheDocument()
  })

  it('reviewers can list only what changed since they last reviewed, from the URL or the checkbox', async () => {
    const fetchMock = stubApi()
    renderQueue(maya, '/submissions?updated=1')
    await screen.findByRole('link', { name: 'Spring debt email' })
    expect(urls(fetchMock)).toEqual(expect.arrayContaining(['/api/submissions/counts?updated=true', '/api/submissions?updated=true&tab=needs_review']))

    const box = screen.getByRole('checkbox', { name: 'Updated since you reviewed' })
    expect(box).toBeChecked()
    await userEvent.click(box)
    expect(screen.getByLabelText('url')).toHaveTextContent(/^\/submissions$/)
  })

  it('ignores "updated" outside the reviewer role', async () => {
    const fetchMock = stubApi()
    renderQueue(priya, '/submissions?updated=1')
    await screen.findByRole('link', { name: 'Spring debt email' })
    expect(urls(fetchMock).filter((u) => u.includes('updated'))).toEqual([])
    expect(screen.queryByRole('checkbox', { name: 'Updated since you reviewed' })).not.toBeInTheDocument()
  })

  it("labels a reviewer's own submission", async () => {
    stubApi([row({ yours: true })])
    renderQueue(jordanReviewer)
    expect(await screen.findByText('Your submission')).toBeInTheDocument()
  })

  it('marketers see their own work by default, in plain words, starting on the first tab with something in it', async () => {
    const fetchMock = stubApi([row({ status: 'changes_requested', accepted_flags: 2, affiliate: null })], { needs_review: 1, waiting: 2, done: 0 })
    renderQueue(priya)

    expect(await screen.findByText('Changes requested – 2 issues to fix')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'My submissions' })).toBeInTheDocument()
    expect(urls(fetchMock)).toContain('/api/submissions?mine=true&tab=waiting')
    expect(screen.getByRole('link', { name: 'New submission' })).toHaveAttribute('href', '/submissions/new')

    await userEvent.click(screen.getByLabelText("Include other marketers' work"))
    expect(urls(fetchMock)).toContain('/api/submissions/counts')
  })

  it('affiliates see their partner, with no partner filter', async () => {
    stubApi([row({ status: 'in_review', total_flags: 5 })])
    renderQueue(samLendFinder)
    expect(await screen.findByText('In review – the pre-check found 5 possible issues')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'LendFinder submissions' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Partner')).not.toBeInTheDocument()
  })

  it('offers every partner the role may see, even when the list is empty', async () => {
    stubApi([])
    renderQueue(maya, '/submissions?affiliate_id=2')
    expect(await screen.findByText('Nothing matches these filters.')).toBeInTheDocument()
    expect(screen.getByLabelText('Partner')).toHaveValue('2') // still shows RateScout, not "Any partner"
    expect(screen.getByRole('option', { name: 'LendFinder' })).toBeInTheDocument()
  })

  it('keeps the selected partner and offers a retry when partners cannot load', async () => {
    let partnerFailures = 1
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url === '/api/affiliates') {
          return partnerFailures-- > 0 ? Promise.reject(new TypeError('offline')) : Promise.resolve(jsonResponse(PARTNERS))
        }
        if (url.startsWith('/api/submissions/counts')) return Promise.resolve(jsonResponse({ needs_review: 0, waiting: 0, done: 0 }))
        return Promise.resolve(jsonResponse([]))
      }),
    )
    renderQueue(maya, '/submissions?affiliate_id=2')

    expect(await screen.findByText(/Couldn't load partners/)).toBeInTheDocument()
    expect(screen.getByLabelText('Partner')).toHaveValue('2')
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('option', { name: 'RateScout' })).toBeInTheDocument()
    expect(screen.queryByText(/Couldn't load partners/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Partner')).toHaveValue('2')
  })

  it("ignores a partner filter in the link for roles that can't use it", async () => {
    stubApi([])
    renderQueue(samLendFinder, '/submissions?affiliate_id=2')
    expect(await screen.findByText('Nothing here right now.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Clear filters' })).not.toBeInTheDocument()
  })

  it('moves between status tabs with the arrow keys', async () => {
    stubApi()
    renderQueue(maya)
    const first = await screen.findByRole('tab', { name: /Needs review/ })
    first.focus()
    await userEvent.keyboard('{ArrowRight}')
    const waiting = screen.getByRole('tab', { name: /Waiting on submitter/ })
    expect(waiting).toHaveFocus()
    expect(waiting).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('url')).toHaveTextContent('/submissions?tab=waiting')
    await userEvent.keyboard('{End}')
    expect(screen.getByRole('tab', { name: /Done/ })).toHaveFocus()
    await userEvent.keyboard('{ArrowRight}')
    expect(first).toHaveFocus() // wraps around
  })

  it('shows a counts failure with a retry, and still lists the first tab for submitters', async () => {
    let countFailures = 1
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url.startsWith('/api/submissions/counts')) {
          return countFailures-- > 0 ? Promise.reject(new TypeError('offline')) : Promise.resolve(jsonResponse({ needs_review: 0, waiting: 3, done: 0 }))
        }
        return Promise.resolve(jsonResponse([row({ status: 'changes_requested', accepted_flags: 1, affiliate: null })]))
      }),
    )
    renderQueue(priya)

    expect(await screen.findByText(/Couldn't load the counts/)).toBeInTheDocument()
    expect(await screen.findByText('Changes requested – 1 issue to fix')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('tab', { name: /Needs your changes\s*3/ })).toBeInTheDocument()
    expect(screen.queryByText(/Couldn't load the counts/)).not.toBeInTheDocument()
  })

  it('says when nothing matches the filters', async () => {
    stubApi([])
    renderQueue(maya, '/submissions?product=credit_card')
    expect(await screen.findByText('Nothing matches these filters.')).toBeInTheDocument()
  })

  it('offers a retry when the list cannot load', async () => {
    let failures = 1
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url === '/api/affiliates') return Promise.resolve(jsonResponse(PARTNERS))
        if (url.startsWith('/api/submissions/counts')) return Promise.resolve(jsonResponse({ needs_review: 1, waiting: 0, done: 0 }))
        return failures-- > 0 ? Promise.reject(new TypeError('offline')) : Promise.resolve(jsonResponse([row()]))
      }),
    )
    renderQueue(maya)
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach the server.")
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('link', { name: 'Spring debt email' })).toBeInTheDocument()
  })
})
