import test from 'node:test';
import assert from 'node:assert/strict';
import { AdditionalInfoDisplay, acceptsAdditional, categoryText, earningsText, marketCap } from '../public/additional-info.js';

const at = value => Date.parse(value) / 1000;
const event = date => ({ date, session: 'time-after-hours', fiscal_period: 'Aug/2026' });
const info = {
    symbol: 'XYZ.US', company_name: 'XYZ & Co. <name>', sector: 'Technology', industry: 'Semiconductors',
    market_cap: '1200000000', earnings: { last: event('2026-10-01'), next: event('2026-10-15') },
    companies_updated_at: '2026-10-07T12:00:00Z', earnings_updated_at: '2026-10-07T12:00:00Z',
    server_time: at('2026-10-07T12:00:00Z'),
};

test('recent actual report wins; next report returns after seven days; past dates are not upcoming', () => {
    assert.equal(earningsText(info).text, 'Last earnings report · 6 days ago');
    const result = earningsText(info, at('2026-10-09T12:00:00Z'));
    assert.equal(result.text, 'Next earnings report · In 6 days');
    assert.match(result.title, /Estimated.*2026-10-15.*After hours/);
    assert.equal(earningsText({ ...info, earnings: { last: null, next: null } }).text, '');
    assert.equal(earningsText({ ...info, earnings: { last: null, next: event('2026-10-06') } }).text, '');
    assert.equal(earningsText({ ...info, earnings: { last: event('2026-10-06'), next: null } }).text, 'Last earnings report · 1 day ago');
});

test('calendar days use New York rather than browser timezone, including the DST transition', () => {
    const value = { ...info, earnings: { last: null, next: event('2026-11-02') } };
    assert.equal(earningsText(value, at('2026-11-01T04:30:00Z')).text, 'Next earnings report · In 1 day');
    assert.equal(earningsText(value, at('2026-11-03T04:30:00Z')).text, 'Earnings today');
    assert.equal(earningsText({ ...value, earnings: { last: event('2026-11-02'), next: null } },
        at('2026-11-03T04:30:00Z')).text, 'Last earnings report · Today');
});

test('earnings tone uses the displayed event and the 30-day boundaries', () => {
    const now = at('2026-10-31T16:00:00Z');
    const tone = (last, next) => earningsText({ ...info, earnings: {
        last: last ? event(last) : null, next: next ? event(next) : null,
    } }, now).tone;
    assert.equal(tone(null, '2026-10-31'), 'upcoming');
    assert.equal(tone(null, '2026-11-30'), 'upcoming');
    assert.equal(tone(null, '2026-12-01'), 'default');
    assert.equal(tone('2026-10-31'), 'reported');
    assert.equal(tone('2026-10-02'), 'reported');
    assert.equal(tone('2026-10-01'), 'default');
    assert.equal(tone('2026-10-24', '2026-11-05'), 'reported');
    assert.equal(tone('2026-10-23', '2026-11-05'), 'upcoming');
});

test('metadata requires matching selection identity independently of chart revisions', () => {
    const selected = { symbol: 'XYZ.US', request_id: 10, mode: 'monitor', source: 'holdings' };
    assert.ok(acceptsAdditional({ ...info, ...selected, type: 'additional_info' }, selected));
    for (const [key, value] of [['symbol', 'OTHER.US'], ['request_id', 9], ['mode', 'scan'], ['source', 'watchlist']])
        assert.equal(acceptsAdditional({ ...info, ...selected, [key]: value }, selected), false);
});

test('categories keep at most two distinct heads without parenthetical or colon detail', () => {
    assert.equal(categoryText('Health Care', 'Biotechnology: Biological Products (No Diagnostic Substances)'), 'Health Care · Biotechnology');
    assert.equal(categoryText('Finance', 'Finance: Consumer Services'), 'Finance');
    assert.equal(categoryText(' Finance ', 'finance: Consumer Services: Other'), 'Finance');
    assert.equal(categoryText('Technology', 'Computer Software: Prepackaged Software'), 'Technology · Computer Software');
    assert.equal(categoryText('Consumer Staples', 'Beverages (Production/Distribution)'), 'Consumer Staples · Beverages');
    assert.equal(categoryText(null, '  Major   Banks  '), 'Major Banks');
    assert.equal(categoryText('Technology', null), 'Technology');
    assert.equal(categoryText(null, null), '');
});

test('nullable fields hide safely and names render as text', () => {
    const nodes = new Map();
    const element = () => ({
        dataset: {},
        setAttribute(key, value) { this[key] = value; },
        append(child) { this.child = child; },
    });
    globalThis.document = {
        getElementById(id) { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); },
        createElement: element,
    };
    const display = new AdditionalInfoDisplay();
    display.update(info);
    assert.equal(nodes.get('daily-company-name').textContent, 'XYZ & Co. <name>');
    assert.equal(nodes.get('daily-classification').textContent, 'Technology · Semiconductors');
    assert.equal(nodes.get('intraday-market-cap').textContent, 'Market Cap 1.2B');
    assert.match(nodes.get('intraday-market-cap').title, /^Market Cap 1,200,000,000 ·/);
    assert.equal(nodes.get('daily-earnings-countdown').textContent, '· 6 days ago');
    assert.equal(nodes.get('daily-earnings')['data-tone'], 'reported');
    display.update({ ...info, companies_stale: true });
    assert.equal(nodes.get('company-name-warning').child.dataset.reason, 'Company data may be stale');
    display.update({ ...info, company_name: 'Fund', sector: '2x Daily Single-stock ETF', industry: 'TSLA',
        etf: { verified_on: '2026-12-28', source: 'https://example.org/fund' },
        market_cap: null, earnings: { last: null, next: null } });
    assert.equal(nodes.get('daily-company-name').title, 'Fund · Verified 2026-12-28 · https://example.org/fund');
    assert.equal(nodes.get('daily-classification').textContent, '2x Daily Single-stock ETF · TSLA');
    assert.ok(nodes.get('intraday-market-cap').hidden && nodes.get('daily-earnings').hidden);
    display.update(null);
    assert.ok(['daily-company-name', 'daily-classification', 'intraday-market-cap', 'daily-earnings'].every(id => nodes.get(id).hidden));
    assert.equal(nodes.get('daily-earnings-label').textContent, '');
    assert.equal(nodes.get('daily-earnings-countdown').textContent, '');
    assert.equal(nodes.get('daily-earnings')['data-tone'], 'default');
    assert.equal(nodes.get('company-name-warning').child.hidden, true);
    for (const cap of [null, '0', '-1', 'NaN', 'Infinity']) assert.equal(marketCap(cap), '');
});
