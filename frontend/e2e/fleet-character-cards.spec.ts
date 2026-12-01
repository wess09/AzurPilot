import {expect, test, type Locator, type Page, type Route} from '@playwright/test'
import {mkdir} from 'node:fs/promises'
import {resolve} from 'node:path'
import {rpc} from './fleet-helpers'

async function themeColor(page: Page, token: string) {
  return page.evaluate(token => {
    const probe = document.createElement('span')
    probe.style.color = `var(${token})`
    document.body.append(probe)
    const color = getComputedStyle(probe).color
    probe.remove()
    return color
  }, token)
}

async function expectNoImageDrag(page: Page, image: Locator) {
  await image.scrollIntoViewIfNeeded()
  await image.evaluate(element => {
    element.setAttribute('data-drag-started', 'false')
    element.addEventListener('dragstart', () => element.setAttribute('data-drag-started', 'true'), {once: true})
  })
  const bounds = (await image.boundingBox())!
  const x = bounds.x + bounds.width / 2, y = bounds.y + bounds.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 60, y + 40, {steps: 10})
  await page.mouse.up()
  await expect(image).toHaveAttribute('data-drag-started', 'false')
}

async function expectNoTextSelection(page: Page, text: Locator) {
  await text.scrollIntoViewIfNeeded()
  await page.evaluate(() => window.getSelection()?.removeAllRanges())
  const bounds = (await text.boundingBox())!
  await page.mouse.move(bounds.x + 2, bounds.y + bounds.height / 2)
  await page.mouse.down()
  await page.mouse.move(bounds.x + Math.min(bounds.width - 2, 120), bounds.y + bounds.height / 2, {steps: 10})
  await page.mouse.up()
  expect(await page.evaluate(() => window.getSelection()?.toString())).toBe('')
}

test('character cards fade in local and domestic art and keep copy edits across views and reloads', async ({page}, info) => {
  const instance = `cards-${info.testId.replace(/[^a-z0-9]/gi, '').slice(-12)}-${info.retry}`
  await page.addInitScript(() => {
    if (location.protocol !== 'http:') return
    localStorage.setItem('azurpilot.theme', localStorage.getItem('azurpilot.theme') ?? 'modern-light')
    localStorage.setItem('azurpilot.color-mode', localStorage.getItem('azurpilot.color-mode') ?? 'light')
    localStorage.setItem('azurpilot.language', localStorage.getItem('azurpilot.language') ?? 'zh-CN')
  })
  const errors: string[] = []
  const remoteTypes = new Map<string, string>()
  let releaseImages!: () => void
  const imageGate = new Promise<void>(resolve => {releaseImages = resolve})
  const imageRoute = async (route: Route) => {await imageGate; await route.continue()}
  await page.route('**/azurlane/ships/*', imageRoute)
  await page.route('**/ship-cards/**', imageRoute)
  page.on('pageerror', error => errors.push(error.message))
  page.on('response', response => {if (response.status() === 200 && response.url().includes('/azurlane/ships/')) remoteTypes.set(response.url(), response.headers()['content-type'] ?? '')})
  await page.goto('/')
  await rpc(page, 'instances.create', {name: instance})
  const catalog = await rpc(page, 'mind.catalog', {instance})
  const identities = [10706, 10517, 20212, 10117, 30184, 29901, 20109, 10706].map((group, index) => {
    const ship = catalog.ships.find(ship => ship.group_type === group && (ship.group === '改造') === (index === 3))!
    expect(ship, `catalog group ${group}`).toBeTruthy()
    return {name: ship.name, group_type: group, rarity: ship.rarity, base_rarity: ship.base_rarity,
      level: 125 - index * 5, full_star: index !== 6, form: index === 3 ? 'retrofit' as const : 'base' as const, review: false}
  })
  const empty = await rpc(page, 'dock.report', {instance})
  const saved = await rpc(page, 'dock.patch', {instance, revision: empty.revision, changes: [
    ...identities, {name: '未知舰船', group_type: null, level: 0, rarity: 'N', base_rarity: 'N', review: true},
  ]})
  await page.goto('about:blank')
  await page.setViewportSize({width: 1280, height: 1000})
  await page.goto(`/#/i/${instance}/task/FleetAnalysis?tab=data`, {waitUntil: 'domcontentloaded'})
  const cards = page.locator('.ledger-ship-card')
  await expect(cards).toHaveCount(9)
  await expect(page.getByRole('button', {name: '角色卡', exact: true})).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.ledger-filters')).not.toHaveAttribute('open')
  const filters = page.locator('.ledger-filters')
  await filters.locator('summary').click()
  const filterButton = filters.locator('button[data-variant=outline]').first()
  await expect(filterButton).toHaveCSS('border-top-color', await themeColor(page, '--sc-border'))
  await filters.screenshot({animations: 'disabled', path: resolve('../log/ship_cards/fleet-filters-light.png')})
  await filters.locator('summary').click()
  const first = saved.ships.find(ship => ship.group_type === 10706)!
  const duplicate = saved.ships.filter(ship => ship.group_type === 10706)[1]!
  const retrofit = saved.ships.find(ship => ship.form === 'retrofit')!
  await expect(page.locator(`#ledger-ship-${retrofit.id} .ledger-card-portrait`)).toHaveAttribute('src', /10117-retrofit\.webp$/)
  const retrofitBadge = page.locator(`#ledger-ship-${retrofit.id}`).getByRole('img', {name: '改造', exact: true})
  await expect(retrofitBadge).toHaveAttribute('title', '改造')
  await expect(retrofitBadge).toHaveAttribute('src', /ship-cards\/retrofit\/ssr-retrofit\.webp$/)
  await expect(retrofitBadge).toHaveAttribute('draggable', 'false')
  await expect(page.locator(`#ledger-ship-${first.id} .ledger-card-form`)).toHaveCount(0)
  await expect(page.locator(`#ledger-ship-${first.id} .ledger-card-identity`)).toContainText('航母')
  await expect(page.locator(`#ledger-ship-${first.id} .ledger-card-identity`)).toContainText('白鹰')
  await page.getByRole('article', {name: /未知舰船/}).scrollIntoViewIfNeeded()
  await expect(page.getByRole('article', {name: /未知舰船/}).locator('.ledger-card-portrait')).toHaveAttribute('src', /unknown-ship\.webp$/)
  await expect(page.getByRole('img', {name: 'UR', exact: true})).toHaveAttribute('src', /ur-emblem\.webp$/)
  await expect(page.locator(`#ledger-ship-${first.id} .ledger-card-nation`)).toHaveAttribute('src', /nationality\/eagle-union\.webp$/)

  const output = resolve('../log/ship_cards')
  await mkdir(output, {recursive: true})
  await cards.first().scrollIntoViewIfNeeded()
  const loadingFrame = cards.first().locator('.remote-image')
  await expect(cards.locator('img:not([data-image-state=loading])')).toHaveCount(0)
  await expect(cards.first().locator('.ledger-card-rarity')).toHaveCSS('opacity', '0')
  const loadingBounds = await cards.first().boundingBox()
  await expect(loadingFrame).toHaveAttribute('data-image-state', 'loading')
  await expect(loadingFrame).toHaveAttribute('aria-busy', 'true')
  await expect(loadingFrame.locator('img')).toHaveCSS('opacity', '0')
  await page.emulateMedia({reducedMotion: 'reduce'})
  expect(await loadingFrame.locator('.remote-image-loader').evaluate(element => getComputedStyle(element).animationName)).toBe('none')
  await page.emulateMedia({reducedMotion: 'no-preference'})
  expect(await loadingFrame.locator('.remote-image-loader').evaluate(element => getComputedStyle(element).animationName)).toBe('spin')
  await page.setViewportSize({width: 1280, height: 1800})
  await page.locator('.fleet-ledger').screenshot({path: resolve(output, 'character-cards-loading.png')})
  await page.setViewportSize({width: 1280, height: 1000})
  // Pause real reveal animations midway so local badges and remote art can be inspected together.
  await page.evaluate(() => {
    const pauseReveal = (event: Event) => {
      if (event.target instanceof HTMLImageElement) {
        for (const animation of event.target.getAnimations()) {
          animation.pause()
          animation.currentTime = 120
        }
      }
    }
    document.documentElement.addEventListener('load', pauseReveal, true)
    Object.assign(window, {resumeImageReveals: () => {
      document.documentElement.removeEventListener('load', pauseReveal, true)
      document.querySelectorAll('img').forEach(image => image.getAnimations().forEach(animation => animation.finish()))
    }})
  })
  releaseImages()
  for (const card of await cards.all()) {
    await card.scrollIntoViewIfNeeded()
    await expect.poll(() => card.locator('.ledger-card-portrait').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
    await expect.poll(() => card.locator('.ledger-card-rarity').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
    const cardId = await card.getAttribute('id')
    const ship = saved.ships.find(ship => `ledger-ship-${ship.id}` === cardId)
    if (ship?.group_type) await expect(card.locator('.ledger-card-portrait')).toHaveAttribute('src', /^https:\/\/image(?:-e)?\.nanoda\.work\/azurlane\/ships\/[^/]+\.webp$/)
  }
  expect(remoteTypes.size).toBeGreaterThan(0)
  await expect(cards.locator('.remote-image[data-image-state=loading]')).toHaveCount(0)
  await expect(cards.locator('img:not([data-image-state=loaded])')).toHaveCount(0)
  for (const image of await cards.first().locator('img').all()) {
    const fade = await image.evaluate(image => {
      const animation = image.getAnimations()[0]!
      return {duration: animation.effect?.getTiming().duration, opacity: Number(getComputedStyle(image).opacity)}
    })
    expect(fade.duration).toBe(240)
    expect(fade.opacity).toBeGreaterThan(0)
    expect(fade.opacity).toBeLessThan(1)
  }
  await page.setViewportSize({width: 1280, height: 1800})
  await page.locator('.fleet-ledger').screenshot({path: resolve(output, 'character-cards-fade-midpoint.png')})
  await page.evaluate(() => (window as unknown as {resumeImageReveals: () => void}).resumeImageReveals())
  await page.setViewportSize({width: 1280, height: 1000})
  const loadedBounds = await cards.first().boundingBox()
  expect(loadedBounds?.width).toBe(loadingBounds?.width)
  expect(loadedBounds?.height).toBe(loadingBounds?.height)
  await page.unroute('**/azurlane/ships/*', imageRoute)
  await page.unroute('**/ship-cards/**', imageRoute)
  expect([...remoteTypes.values()].every(type => type.startsWith('image/webp'))).toBe(true)
  for (const icon of await cards.first().locator('img:not(.ledger-card-portrait)').all()) {
    expect(await icon.evaluate((img: HTMLImageElement) => new URL(img.src).origin)).toBe(new URL(page.url()).origin)
  }
  await page.getByRole('heading', {name: '舰船数据', exact: true}).scrollIntoViewIfNeeded()
  await page.screenshot({animations: 'disabled', path: resolve(output, 'character-cards-desktop.png')})
  await page.setViewportSize({width: 1280, height: 1800})
  await page.locator('.fleet-ledger').screenshot({animations: 'disabled', path: resolve(output, 'character-cards.png')})
  await page.setViewportSize({width: 1280, height: 1000})
  for (const image of await cards.first().locator('img').all()) await expectNoImageDrag(page, image)
  await expectNoTextSelection(page, cards.first().locator('h3'))
  // Editing is portalled into the same shared dialog used by the overview.
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('.ledger-edit-field')).toHaveCount(0)
  const card = page.locator(`#ledger-ship-${first.id}`)
  const edit = card.getByRole('button', {name: '编辑舰船', exact: true})
  const dialog = page.getByRole('dialog', {name: '编辑舰船', exact: true})
  await page.getByRole('button', {name: '批量选择', exact: true}).click()
  const selection = card.getByRole('checkbox')
  await selection.check()
  await expect(selection).toBeChecked()
  await page.getByRole('button', {name: '批量选择', exact: true}).click()
  const originalHeight = await card.evaluate(element => element.getBoundingClientRect().height)
  await edit.click()
  await expect(dialog).toBeVisible()
  await expect(dialog.locator('.remote-image')).toHaveAttribute('data-image-state', 'loaded')
  await expect(dialog.locator('img:not([data-image-state=loaded])')).toHaveCount(0)
  await expect(dialog).toHaveCSS('border-top-color', await themeColor(page, '--sc-border'))
  for (const image of await dialog.locator('img').all()) await expectNoImageDrag(page, image)
  await expectNoTextSelection(page, dialog.locator('.ledger-edit-identity-text strong'))
  const nameInput = dialog.getByLabel(`舰名 · ${first.name} #${first.id}`, {exact: true})
  await nameInput.focus()
  await nameInput.press('ControlOrMeta+A')
  expect(await nameInput.evaluate((input: HTMLInputElement) => [input.selectionStart, input.selectionEnd])).toEqual([0, first.name.length])
  await expect(dialog.getByRole('switch', {name: `需要核对 · ${first.name} #${first.id}`, exact: true})).not.toBeChecked()
  expect(await card.evaluate(element => element.getBoundingClientRect().height)).toBe(originalHeight)
  await dialog.getByLabel(`等级 · ${first.name} #${first.id}`, {exact: true}).fill('122')
  await dialog.getByRole('button', {name: '取消', exact: true}).click()
  await expect(dialog).toHaveCount(0)
  await expect(card.locator('.ledger-card-level')).toHaveText('Lv.125')
  // A table draft belonging to a different physical copy must survive the dialog save.
  await page.getByRole('button', {name: '表格', exact: true}).click()
  await page.getByLabel(`等级 · ${duplicate.name} #${duplicate.id}`, {exact: true}).fill('91')
  await page.getByRole('button', {name: '角色卡', exact: true}).click()
  await edit.click()
  await dialog.getByLabel(`等级 · ${first.name} #${first.id}`, {exact: true}).fill('123')
  await expect(card).toHaveClass(/ledger-modified/)
  await page.screenshot({animations: 'disabled', path: resolve(output, 'character-edit-desktop.png')})
  await dialog.screenshot({animations: 'disabled', path: resolve(output, 'character-edit-dialog.png')})
  await dialog.getByRole('button', {name: '保存', exact: true}).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByText('舰船数据已保存', {exact: true})).toBeVisible()
  await page.getByRole('button', {name: '表格', exact: true}).click()
  await expect(page.getByLabel(`等级 · ${first.name} #${first.id}`, {exact: true})).toHaveValue('123')
  await expect(page.getByLabel(`等级 · ${duplicate.name} #${duplicate.id}`, {exact: true})).toHaveValue('91')
  expect((await rpc(page, 'dock.report', {instance})).ships.find(ship => ship.id === duplicate.id)?.level).toBe(duplicate.level)
  await page.getByRole('button', {name: '放弃草稿', exact: true}).click()
  await page.getByRole('button', {name: '角色卡', exact: true}).click()
  await page.reload()
  await expect(card.locator('.ledger-card-level')).toHaveText('Lv.123')
  const updated = await rpc(page, 'dock.report', {instance})
  expect(updated.ships.find(ship => ship.id === first.id)?.level).toBe(123)
  expect(updated.ships.find(ship => ship.id === duplicate.id)?.level).toBe(duplicate.level)

  await page.getByRole('combobox', {name: '排序依据', exact: true}).click()
  await page.getByRole('option', {name: '等级', exact: true}).click()
  await page.getByRole('button', {name: '升序', exact: true}).click()
  await expect(cards.first().locator('.ledger-card-level')).toHaveText('Lv.123')
  await page.getByRole('searchbox').fill(first.name)
  await expect(cards).toHaveCount(2)
  await page.getByRole('searchbox').fill('')

  await page.evaluate(() => {
    localStorage.setItem('azurpilot.theme', 'modern-dark')
    localStorage.setItem('azurpilot.color-mode', 'dark')
  })
  await page.reload()
  await expect(cards).toHaveCount(9)
  await filters.locator('summary').click()
  await expect(filterButton).toHaveCSS('border-top-color', await themeColor(page, '--sc-input'))
  await filters.screenshot({animations: 'disabled', path: resolve(output, 'fleet-filters-dark.png')})
  if (await page.locator('.ledger-filters').getAttribute('open') !== null) await page.locator('.ledger-filters summary').click()
  await page.getByRole('heading', {name: '舰船数据', exact: true}).scrollIntoViewIfNeeded()
  await page.screenshot({animations: 'disabled', path: resolve(output, 'character-cards-dark.png')})
  await page.setViewportSize({width: 375, height: 844})
  await expect(cards).toHaveCount(9)
  expect(await page.locator('.ledger-card-grid').evaluate(element => getComputedStyle(element).gridTemplateColumns.split(' ').length)).toBe(2)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await edit.click()
  await expect(dialog.getByLabel(`等级 · ${first.name} #${first.id}`, {exact: true})).toBeVisible()
  await dialog.getByLabel(`等级 · ${first.name} #${first.id}`, {exact: true}).fill('122')
  await page.screenshot({animations: 'disabled', path: resolve(output, 'character-edit-mobile.png')})
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(card.locator('.ledger-card-level')).toHaveText('Lv.123')
  await expect(edit).toBeFocused()
  // Cancelling a newly added card removes the temporary row.
  await page.getByRole('button', {name: '添加舰船', exact: true}).click()
  const addition = page.getByRole('dialog')
  await expect(addition).toBeVisible()
  await expect(cards).toHaveCount(10)
  await addition.getByRole('button', {name: '取消', exact: true}).click()
  await expect(cards).toHaveCount(9)
  await page.getByRole('heading', {name: '舰船数据', exact: true}).scrollIntoViewIfNeeded()
  await page.screenshot({animations: 'disabled', path: resolve(output, 'character-cards-mobile.png')})
  const portrait = card.locator('.ledger-card-portrait'), remote = (await portrait.getAttribute('src'))!
  await page.route(remote, route => route.abort())
  await page.reload()
  await expect(portrait).toHaveAttribute('src', /^https:\/\/image\.azurpilot\.com\/azurlane\/ships\//)
  await expect(portrait.locator('..')).toHaveAttribute('data-image-state', 'loaded')
  const mirror = (await portrait.getAttribute('src'))!
  await page.route(mirror, route => route.abort())
  await page.reload()
  await expect(portrait).toHaveAttribute('src', /ship-cards\/unknown-ship\.webp$/)
  await expect(portrait.locator('..')).toHaveAttribute('data-image-state', 'loaded')
  await page.unroute(remote)
  await page.unroute(mirror)
  await expect(card.locator('.ledger-card-rarity')).toHaveAttribute('src', /rarity\/cn\/ssr-emblem\.webp$/)
  await expect(card.locator('.ledger-card-rarity')).toHaveAttribute('alt', 'SSR')
  await page.evaluate(() => localStorage.setItem('azurpilot.language', 'en-US'))
  await page.reload()
  await card.scrollIntoViewIfNeeded()
  await expect(card.locator('.ledger-card-rarity')).toHaveAttribute('src', /rarity\/ssr-emblem\.webp$/)
  await expect(card.locator('.ledger-card-rarity')).toHaveAttribute('alt', 'SR')
  const retrofitCard = page.locator(`#ledger-ship-${retrofit.id}`)
  await retrofitCard.scrollIntoViewIfNeeded()
  await expect(retrofitCard.locator('.ledger-card-form')).toHaveAttribute('src', /ship-cards\/retrofit\/en\/ssr-retrofit\.webp$/)
  await expect(retrofitCard.locator('.ledger-card-form')).toHaveAttribute('title', 'Retrofit')
  await expect.poll(() => retrofitCard.locator('.ledger-card-form').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0)
  for (const [language, title] of [['zh-TW', '改造'], ['ja-JP', '改造'], ['zh-CN-neko', '改造喵~'], ['zh-CN', '改造']]) {
    await page.evaluate(language => localStorage.setItem('azurpilot.language', language), language!)
    await page.reload()
    await retrofitCard.scrollIntoViewIfNeeded()
    await expect(retrofitCard.locator('.ledger-card-form')).toHaveAttribute('src', /ship-cards\/retrofit\/ssr-retrofit\.webp$/)
    await expect(retrofitCard.locator('.ledger-card-form')).toHaveAttribute('title', title!)
    await expect.poll(() => retrofitCard.locator('.ledger-card-form').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0)
    await expect(retrofitCard.locator('.ledger-card-rarity')).toHaveAttribute('src', /rarity\/cn\/ssr-emblem\.webp$/)
  }
  expect(errors).toEqual([])
})


