/**
 * Historical Fold workflows, paired against the same Orbit seed.
 * Evidence is read only by the evaluation runner *after* the detectors capture
 * their inputs. Neither actions nor checks branch on a revision or port.
 * Sources in Fold 4142daa: e2e/mobile.spec.ts, tests/dialogs.test.tsx and
 * src/components/{Dialogs,Workspace,Kanban}.tsx. See also b3e7822 README.
 */
const mobile = { width: 384, height: 661 }
const desktop = { width: 1280, height: 800 }
const searchField = 'input[aria-label="작업 검색"]'
const newName = 'dialog[aria-label="새 프로젝트"] input[data-focus]'
const checklist = 'input[aria-label="체크리스트 항목 추가"]'
const reviewCards = '.lane[aria-label="검토 중"] .taskCard'
const draft = '모바일 접근성 개선'
const searchStart = 'button[aria-label="검색"]'

const check = (kind, selector, label, value) =>
  value === undefined ? { kind, selector, label } : { kind, selector, label, value }

async function settle(page) {
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done))))
  })
}

async function ready(page) {
  await page.locator('.connection.live').first().waitFor({ state: 'attached', timeout: 12000 })
  await page.locator('.lane .taskCard').first().waitFor()
  await settle(page)
}

async function openSearch(page, phone) {
  await ready(page)
  const trigger = phone ? page.locator('button[aria-label="통합 검색"]').first() : page.locator(searchStart)
  if (phone) await trigger.tap()
  else await trigger.click()
  await page.locator(searchField + ':focus').waitFor()
  await page.locator('.activeResult').waitFor()
  await settle(page)
}

function scenario(spec) {
  return { engine: 'chromium', path: '/?p=orbit', ports: [4731, 4732],
    viewport: spec.mobile ? mobile : desktop, control: false, ...spec }
}

function boardSwipe(scroll) {
  return scenario({
    id: scroll ? 'lane-bottom' : 'lane-top',
    title: scroll ? '긴 열 끝에서 짧은 열로 이동' : '첫 카드에서 옆 열로 이동',
    goal: 'After moving horizontally to the 검토 중 board column, its existing tasks must be visible immediately.',
    steps: ['모바일 보드의 할 일 열 열기', ...(scroll ? ['맨 아래까지 스크롤'] : []), '검토 중 열로 가로 이동'],
    mobile: true, viewport: { width: 360, height: 544 },
    control: !scroll,
    checks: [check('visible', reviewCards, '검토 중 작업 존재'), check('inViewport', reviewCards, '검토 중 첫 카드 노출')],
    note: '브라우저의 가로·세로 스크롤 위치를 직접 이동합니다. 실제 손가락 제스처 검사는 별도입니다.',
    async prepare(page) {
      await ready(page)
      const top = await page.locator('.lane').first().evaluate((el, scroll) => {
        const area = el.scrollHeight > el.clientHeight ? el : el.closest('.board')
        area.scrollTop = scroll ? area.scrollHeight : 0
        return area.scrollTop
      }, scroll)
      if (scroll && top <= 60) throw new Error('할 일 열이 충분히 길지 않습니다.')
      await settle(page)
      return { top }
    },
    async act(page) {
      await page.locator('.workArea.board').evaluate(board => {
        const target = board.querySelector('.lane[aria-label="검토 중"]')
        board.scrollLeft += target.getBoundingClientRect().left - board.getBoundingClientRect().left - 15
      })
      await settle(page)
      await page.waitForTimeout(180)
    },
    async oracle(page, { top }) {
      const result = await page.locator('.lane[aria-label="검토 중"]').evaluate(el => {
        const outer = el.closest('.board').getBoundingClientRect()
        const lane = el.getBoundingClientRect()
        const cards = [...el.querySelectorAll('.taskCard')]
        return {
          total: cards.length, moved: lane.left >= -2 && lane.left < 80,
          readable: cards.filter(card => {
            const box = card.getBoundingClientRect()
            const y = Math.min(box.bottom, outer.bottom) - Math.max(box.top, outer.top)
            const x = Math.min(box.right, outer.right) - Math.max(box.left, outer.left)
            return x >= box.width * .7 && y >= box.height * .5
          }).length,
        }
      })
      if (!result.total || !result.moved) throw new Error('검토 중 열의 시드 또는 가로 이동을 확인하세요.')
      return { defect: result.readable === 0,
        evidence: '세로 ' + top + 'px 위치에서 전환 후 검토 중 카드 ' + result.total + '개 중 ' + result.readable + '개가 절반 이상 보임' }
    },
  })
}

function confirmSearch(ime) {
  return scenario({
    id: ime ? 'ime-confirm' : 'open-result',
    title: ime ? '한글 조합 확정 중 검색창 유지' : '일반 Enter로 검색 결과 열기',
    goal: ime ? 'Committing Korean text with an IME must leave the search input and matches open. It must not open a task yet.'
      : 'Pressing Enter on the matched search result must open the corresponding task details.',
    steps: ['통합 검색 열기', '알림 입력', ime ? '한글 조합 확정 Enter 전달' : '일반 Enter 누르기'],
    mobile: false,
    control: !ime,
    checks: ime ? [check('focused', searchField, '검색란 포커스 유지'), check('value', searchField, '검색어 유지', '알림')]
      : [check('visible', 'dialog[aria-label="작업 상세"]', '작업 상세 열림')],
    note: ime ? '실제 한글 키보드 대신 Fold 회귀 테스트와 같은 keyCode 229, isComposing false인 Enter 키 이벤트를 전달합니다.' : '',
    async prepare(page) {
      await openSearch(page, false)
      await page.locator(searchField).fill('알림')
      await page.locator('.activeResult').filter({ hasText: '푸시 알림' }).waitFor()
      await settle(page)
      return { search: await page.locator(searchField).inputValue() }
    },
    async act(page) {
      if (ime) {
        const keyCode = await page.locator(searchField).evaluate(el => {
          const action = new KeyboardEvent('keydown', {
            key: 'Enter', code: 'Enter', keyCode: 229, which: 229,
            isComposing: false, cancelable: true, bubbles: true,
          })
          el.dispatchEvent(action)
          return action.keyCode
        })
        if (keyCode !== 229) throw new Error('이 브라우저에서는 IME 조합 이벤트를 전달할 수 없습니다.')
      } else {
        await page.keyboard.press('Enter')
      }
      await page.waitForFunction(() => document.querySelector('dialog[open]'))
      await page.waitForTimeout(160)
      await settle(page)
    },
    async oracle(page, { search }) {
      const { panel, value, match } = await page.evaluate(() => ({
        panel: document.querySelector('dialog[open]')?.getAttribute('aria-label') || '없음',
        value: document.querySelector('input[aria-label="작업 검색"]')?.value,
        match: document.querySelector('[aria-label="작업 제목"]')?.value?.includes('푸시 알림'),
      }))
      return { defect: ime ? panel !== '통합 검색' || value !== search : panel !== '작업 상세' || !match,
        evidence: (ime ? '조합 확정' : '일반') + ' Enter 직후 열린 창은 ' + panel + (match ? ' · 푸시 알림 작업' : '') }
    },
  })
}

export const scenarios = [
  boardSwipe(true),
  scenario({
    id: 'search-shift', title: '검색 결과가 줄어들 때 입력란 위치',
    goal: 'The mobile search field should stay anchored while typing, even when only one match remains.',
    steps: ['모바일 통합 검색 열기', '알림 입력', '검색 결과가 하나로 줄어든 후 입력란 위치 확인'],
    mobile: true,
    checks: [check('value', searchField, '검색어 유지', '알림'), check('stable', searchField, '검색란 위치 유지', 16)],
    async prepare(page) {
      await openSearch(page, true)
      const count = await page.locator('.results .rowAction').count()
      if (count < 3) throw new Error('검색 결과가 감소하기 전의 시드가 부족합니다.')
      return { count, pos: (await page.locator(searchField).boundingBox()).y }
    },
    async act(page) {
      await page.locator(searchField).fill('알림')
      await page.locator('.activeResult').filter({ hasText: '푸시 알림' }).waitFor()
      await settle(page)
    },
    async oracle(page, { pos, count }) {
      const left = await page.locator('.results .rowAction').count()
      if (left !== 1) throw new Error('알림 검색 결과가 1개가 아닙니다.')
      const y = await page.locator(searchField).evaluate(input => input.getBoundingClientRect().top)
      return { defect: Math.abs(y - pos) >= 2, evidence: '결과 ' + count + '→1개, 입력란 위쪽 ' + Math.round(pos) + '→' + Math.round(y) + 'px' }
    },
  }),
  scenario({
    id: 'keyboard-field', title: '키보드 위의 체크리스트 입력란',
    goal: 'The focused checklist entry field must stay fully visible above the keyboard after the visible viewport shrinks.',
    steps: ['할 일에 새 작업 열기', '체크리스트 추가 입력란 선택', '가상 키보드 영역만큼 보이는 화면 축소'],
    mobile: true,
    checks: [check('focused', checklist, '입력란 선택 유지'), check('inViewport', checklist, '가시 영역에 입력란 노출')],
    note: '실기기 키보드를 띄우지 않고 Fold의 회귀 테스트처럼 visualViewport 높이와 상단 여백을 변경합니다.',
    async prepare(page) {
      await ready(page)
      await page.getByLabel('할 일에 작업 추가', { exact: true }).tap()
      await page.locator(checklist).tap()
      await page.locator(checklist + ':focus').waitFor()
      await settle(page)
    },
    async act(page) {
      await page.setViewportSize({ width: 384, height: 320 })
      await settle(page)
      await page.evaluate(() => {
        Object.defineProperties(window.visualViewport, {
          height: { configurable: true, value: 175 },
          offsetTop: { configurable: true, value: 16 },
        })
        window.visualViewport.dispatchEvent(new Event('resize'))
      })
      await settle(page)
    },
    async oracle(page) {
      const { y, height } = await page.locator(checklist).boundingBox()
      const bottom = y + height
      return { defect: y < 15 || bottom > 192, evidence: '가시 영역 16~191px, 입력란 ' + Math.round(y) + '~' + Math.round(bottom) + 'px' }
    },
  }),
  confirmSearch(true),
  scenario({
    id: 'draft-shortcut', title: '전역 단축키를 누른 뒤 초안 유지',
    goal: 'The new project dialog and its unsaved name must stay intact when Ctrl+K is pressed inside the name field.',
    steps: ['새 프로젝트 창 열기', '프로젝트 이름 입력', '이름을 편집하는 중 Ctrl+K 누르기'],
    mobile: false,
    checks: [check('visible', 'dialog[aria-label="새 프로젝트"]', '새 프로젝트 창 유지'), check('value', newName, '프로젝트 초안 유지', draft)],
    async prepare(page) {
      await ready(page)
      await page.getByRole('button', { name: '새 프로젝트', exact: true }).click()
      await page.locator(newName).fill(draft)
      await settle(page)
    },
    async act(page) {
      await page.keyboard.press('Control+k')
      await settle(page)
    },
    async oracle(page) {
      const state = await page.evaluate(() => ({
        panel: document.querySelector('dialog[open]')?.getAttribute('aria-label'),
        name: document.querySelector('dialog[open] input[placeholder^="예)"]')?.value,
      }))
      return { defect: state.name !== draft, evidence: '단축키 후 열린 창은 ' + state.panel + ', 프로젝트 이름 ' + (state.name === draft ? '유지' : '표시 안 됨') }
    },
  }),
  scenario({
    id: 'swipe-drag', title: '카드에서 잠시 멈췄다가 세로로 밀기',
    goal: 'Pausing for 300 ms on a card and swiping up should scroll its column without picking up the card.',
    steps: ['할 일 두 번째 카드에 손가락 접촉', '300ms 대기', '위로 120px 밀기'],
    mobile: true,
    checks: [check('hidden', '.taskCard.lifted', '드래그 중인 카드 없음')],
    note: 'Chromium CDP의 터치 주입을 사용하며 손가락을 떼기 전 상태를 검사합니다. 실제 휴대폰 측정은 아닙니다.',
    async prepare(page) {
      await ready(page)
      const box = await page.locator('.lane').first().locator('.taskCard').nth(1).boundingBox()
      const y = Math.round(box.y + 25)
      if (y < 140 || y > mobile.height) throw new Error('두 번째 카드가 보이지 않습니다.')
      return { y, cdp: await page.context().newCDPSession(page) }
    },
    async act(page, { y, cdp }) {
      const point = (type, h) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: [{ x: 150, y: h }] })
      await point('touchStart', y)
      await page.waitForTimeout(300)
      for (let i = 1; i <= 6; i++) await point('touchMove', y - 20 * i)
      await settle(page)
    },
    async oracle(page, { cdp }) {
      try {
        const top = await page.locator('.lane').first().evaluate(el => Math.max(el.scrollTop, el.closest('.board').scrollTop))
        const dragged = await page.locator('.taskCard.ghost').count()
        return { defect: !!dragged || top < 30, evidence: '스크롤 ' + Math.round(top) + 'px, 이동 중인 원본 카드 ' + dragged + '개' }
      } finally {
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchCancel', touchPoints: [] })
        await cdp.detach()
      }
    },
  }),
  scenario({
    id: 'focus-return', title: '검색창을 닫은 뒤 포커스 복원',
    goal: 'Dismiss the search dialog. Keyboard focus must return to the visible search button that opened it.',
    steps: ['검색 버튼 클릭', '통합 검색창 확인', 'Esc로 닫기'],
    engine: 'webkit', mobile: false,
    checks: [check('hidden', searchField, '검색창 닫힘'), check('focused', searchStart, '검색 버튼에 포커스 복원')],
    note: 'Playwright WebKit으로 재현합니다. Safari 실기기 측정은 아닙니다.',
    async prepare(page) { await openSearch(page, false) },
    async act(page) {
      await page.keyboard.press('Escape')
      await settle(page)
    },
    async oracle(page) {
      const active = await page.evaluate(() => document.activeElement?.getAttribute('aria-label') || document.activeElement?.tagName)
      return { defect: active !== '검색', evidence: '닫은 뒤 포커스 위치 ' + active }
    },
  }),
  boardSwipe(false),
  confirmSearch(false),
  scenario({
    id: 'checklist-edit', title: '체크리스트 입력 중 텍스트 유지',
    goal: 'Editing the checklist entry must keep the input focused, fully visible and retain the entered text.',
    steps: ['새 작업 열기', '체크리스트 항목 입력', '저장 전 입력 상태 확인'],
    mobile: true, control: true,
    checks: [check('focused', checklist, '입력란 선택 유지'), check('value', checklist, '작성 내용 유지', '안내 확인'), check('inViewport', checklist, '입력란 노출')],
    async prepare(page) {
      await ready(page)
      await page.getByLabel('할 일에 작업 추가', { exact: true }).tap()
      await page.locator(checklist).tap()
      await settle(page)
    },
    async act(page) {
      await page.locator(checklist).fill('안내 확인')
      await settle(page)
    },
    async oracle(page) {
      const ok = await page.locator(checklist).evaluate(el => {
        const box = el.getBoundingClientRect()
        return el.matches(':focus') && el.value === '안내 확인' && box.top >= 0 && box.bottom <= innerHeight
      })
      return { defect: !ok, evidence: '입력값·포커스·표시 위치 ' + (ok ? '유지' : '이상') }
    },
  }),
]
