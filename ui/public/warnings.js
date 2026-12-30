const OPEN_DELAY = 400;
const CLOSE_DELAY = 100;
let tooltip;
let anchor;
const keepActions = new WeakMap();
let fixed = false;
let timer;
export function warningCapsule(node, reason) {
    if (node.textContent !== reason)
        node.textContent = reason;
    node.hidden = !reason;
}
function close() {
    window.clearTimeout(timer);
    anchor?.removeAttribute('aria-describedby');
    fixed = false;
    anchor = undefined;
    if (tooltip)
        tooltip.hidden = true;
}
export function positionWarning() {
    if (!anchor || !tooltip || tooltip.hidden)
        return;
    if (!anchor.isConnected || !anchor.getClientRects().length) {
        close();
        return;
    }
    const rect = anchor.getBoundingClientRect();
    const width = tooltip.offsetWidth, height = tooltip.offsetHeight;
    const left = rect.right + width + 12 <= window.innerWidth ? rect.right + 4 : rect.left - width - 4;
    tooltip.style.left = Math.max(8, left) + 'px';
    tooltip.style.top = Math.max(8, Math.min(window.innerHeight - height - 8, rect.top + (rect.height - height) / 2)) + 'px';
}
function hideSoon(button) {
    if (anchor !== button || fixed)
        return;
    window.clearTimeout(timer);
    if (tooltip?.hidden !== false)
        close();
    else
        timer = window.setTimeout(close, CLOSE_DELAY);
}
function show(button) {
    const reason = button.dataset.reason;
    if (!reason || !button.isConnected) {
        close();
        return;
    }
    if (!tooltip) {
        tooltip = document.createElement('div');
        tooltip.id = 'warning-detail';
        tooltip.className = 'warning-capsule warning-detail';
        tooltip.onpointerenter = () => window.clearTimeout(timer);
        tooltip.onpointerleave = () => { if (anchor)
            hideSoon(anchor); };
        document.body.append(tooltip);
        window.addEventListener('scroll', close, true);
        window.addEventListener('resize', positionWarning);
        document.addEventListener('pointerdown', event => {
            if (anchor && !anchor.contains(event.target) && !tooltip.contains(event.target))
                close();
        }, true);
        window.addEventListener('keydown', event => {
            if (event.key !== 'Escape' || tooltip.hidden)
                return;
            close();
            event.preventDefault();
            event.stopPropagation();
        }, true);
    }
    const keep = keepActions.get(button);
    tooltip.setAttribute('role', keep ? 'group' : 'tooltip');
    tooltip.classList.toggle('warning-action', !!keep);
    warningCapsule(tooltip, reason);
    if (keep) {
        const action = document.createElement('button');
        action.type = 'button';
        action.textContent = 'Keep';
        action.onpointerdown = event => event.preventDefault();
        action.onblur = () => { if (anchor === button)
            close(); };
        action.onclick = () => {
            close();
            if (button.isConnected)
                keep();
        };
        tooltip.prepend(action);
    }
    button.setAttribute('aria-describedby', tooltip.id);
    positionWarning();
}
export function warningButton(container, label, keep) {
    const button = document.createElement('button');
    if (keep)
        keepActions.set(button, keep);
    button.type = 'button';
    button.className = 'warning-icon';
    button.textContent = '!';
    button.hidden = true;
    button.setAttribute('aria-label', label);
    const open = (delay) => {
        if (delay && fixed && anchor !== button)
            return;
        if (anchor !== button) {
            close();
            anchor = button;
        }
        window.clearTimeout(timer);
        if (delay && tooltip?.hidden !== false)
            timer = window.setTimeout(() => show(button), delay);
        else
            show(button);
    };
    button.onpointerenter = event => { if (event.pointerType !== 'touch')
        open(OPEN_DELAY); };
    button.onpointerleave = () => hideSoon(button);
    button.onfocus = () => { if (button.matches(':focus-visible'))
        open(0); };
    button.onblur = event => {
        if (anchor === button && !tooltip?.contains(event.relatedTarget))
            close();
    };
    if (keep)
        button.onkeydown = event => {
            if (event.key === 'Tab' && !event.shiftKey && anchor === button && !tooltip?.hidden) {
                event.preventDefault();
                tooltip?.querySelector('button')?.focus();
            }
        };
    button.onclick = event => { event.stopPropagation(); open(0); fixed = !!keep; };
    container.append(button);
    return button;
}
export function setWarning(button, reason = '') {
    if (button.dataset.reason === reason)
        return;
    button.dataset.reason = reason;
    button.hidden = !reason;
    if (anchor !== button)
        return;
    if (!reason)
        close();
    else if (tooltip?.hidden === false)
        show(button);
}
