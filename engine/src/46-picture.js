/* Picture live part and photo fitting for every photo slot.
   Whole photos get a frame that follows their shape; wide crops keep at most a fifth. */
PART.picture = (slide, el) => ({
  draw() {
    const figure = $('.pic', el);
    if (!figure) return;
    if (slide.image) {
      if (!figure.querySelector('.picmedia')) {
        figure.innerHTML = `<div class="picmedia">${photoTag(slide)}</div>`;
      }
      return;
    }
    if (!figure.firstChild) figure.innerHTML = `<div ${fx(1)}></div>`;
    const box = figure.firstChild;
    const w = box.clientWidth || 1, h = box.clientHeight || 1;
    if (box.firstChild && box._size === w + 'x' + h) return;
    box._size = w + 'x' + h;
    box.innerHTML = art(slide, w, h);
    refreshEffects(el);
  }
});

const photoStageScale = () => (stage.getBoundingClientRect().width / 1920) || 1;

function photoBox(node, slide) {
  const k = photoStageScale();
  const r = node.getBoundingClientRect(), s = slide.getBoundingClientRect();
  return {
    left: (r.left - s.left) / k, top: (r.top - s.top) / k,
    right: (r.right - s.left) / k, bottom: (r.bottom - s.top) / k,
    width: r.width / k, height: r.height / k
  };
}

function clearPhotoInline(el) {
  if (!el) return;
  ['width', 'height', 'top', 'bottom', 'left', 'right', 'padding',
    'inset-inline-start', 'inset-inline-end', 'inset-inline', 'display', 'align-items',
    'text-align'].forEach(name => el.style.removeProperty(name));
}

function clearPhotoPhoto(img) {
  img.style.removeProperty('width');
  img.style.removeProperty('height');
  img.style.removeProperty('object-fit');
  img.classList.remove('whole');
}

function cropLoss(nw, nh, frameW, frameH) {
  if (!frameW || !frameH || !nw || !nh) return 0;
  const imageAspect = nw / nh, frameAspect = frameW / frameH;
  return 1 - Math.min(imageAspect / frameAspect, frameAspect / imageAspect);
}

function photoFitMode(img, nw, nh, frameW, frameH) {
  if (img.classList.contains('fit-cover')) return 'cover';
  if (img.classList.contains('fit-contain')) return 'contain';
  return cropLoss(nw, nh, frameW, frameH) > .2 ? 'contain' : 'cover';
}

function innerMetrics(node) {
  const cs = getComputedStyle(node);
  return {
    padX: (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0) +
      (parseFloat(cs.borderLeftWidth) || 0) + (parseFloat(cs.borderRightWidth) || 0),
    padY: (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0) +
      (parseFloat(cs.borderTopWidth) || 0) + (parseFloat(cs.borderBottomWidth) || 0)
  };
}

function fitWhole(nw, nh, maxW, maxH) {
  const k = Math.max(0.0001, Math.min(maxW / nw, maxH / nh));
  return {w: Math.max(1, Math.floor(nw * k)), h: Math.max(1, Math.floor(nh * k))};
}

function fitArticlePhoto(img, box) {
  clearPhotoPhoto(img);
  const nw = img.naturalWidth, nh = img.naturalHeight;
  if (!nw || !nh) return;
  const metrics = innerMetrics(box);
  const maxW = box.clientWidth - metrics.padX;
  const maxH = box.clientHeight - metrics.padY;
  if (maxW <= 0 || maxH <= 0) return;
  const mode = photoFitMode(img, nw, nh, maxW, maxH);
  if (mode === 'contain') {
    const size = fitWhole(nw, nh, maxW, maxH);
    img.style.width = size.w + 'px';
    img.style.height = size.h + 'px';
    img.style.objectFit = 'contain';
    img.classList.add('whole');
  } else {
    img.style.objectFit = 'cover';
  }
}

function fitQuotePhoto(img) {
  const qfig = img.closest('.qfig');
  if (!qfig) return;
  clearPhotoInline(qfig);
  clearPhotoPhoto(img);
  const nw = img.naturalWidth, nh = img.naturalHeight;
  if (!nw || !nh) return;
  const maxW = qfig.clientWidth, maxH = qfig.clientHeight;
  if (maxW <= 0 || maxH <= 0) return;
  const metrics = innerMetrics(qfig);
  const mode = photoFitMode(img, nw, nh, maxW - metrics.padX, maxH - metrics.padY);
  if (mode === 'contain') {
    const size = fitWhole(nw, nh, maxW - metrics.padX, maxH - metrics.padY);
    qfig.style.width = (size.w + metrics.padX) + 'px';
    qfig.style.height = (size.h + metrics.padY) + 'px';
    img.style.objectFit = 'contain';
    img.classList.add('whole');
  } else {
    img.style.objectFit = 'cover';
  }
}

function placePicture(pic, left, top, width, height) {
  pic.style.insetInlineStart = left + 'px';
  pic.style.insetInlineEnd = 'auto';
  pic.style.top = top + 'px';
  pic.style.bottom = 'auto';
  pic.style.width = width + 'px';
  pic.style.height = height + 'px';
}

function fitPictureSlide(img, slide) {
  const pic = img.closest('.pic');
  const media = img.parentElement;
  if (!pic || !media) return;
  const say = slide.querySelector(':scope > .say');
  clearPhotoInline(pic);
  clearPhotoInline(say);
  media.style.removeProperty('width');
  media.style.removeProperty('height');
  clearPhotoPhoto(img);
  slide.classList.remove('tall-photo');
  const nw = img.naturalWidth, nh = img.naturalHeight;
  if (!nw || !nh) return;
  const orig = photoBox(pic, slide);
  const metrics = innerMetrics(pic);
  const rtlDir = getComputedStyle(slide).direction === 'rtl';
  const startInset = rtlDir ? Math.max(0, 1920 - orig.right) : Math.max(0, orig.left);
  const endInset = rtlDir ? Math.max(0, orig.left) : Math.max(0, 1920 - orig.right);
  const desired = img.classList.contains('fit-cover') ? 'cover'
    : img.classList.contains('fit-contain') ? 'contain' : 'auto';
  const tall = nw / nh < .85 && say && say.textContent.trim();
  if (tall) {
    slide.classList.add('tall-photo');
    const head = slide.querySelector('.h');
    const headBox = head ? photoBox(head, slide) : null;
    const sayBox = photoBox(say, slide);
    const edge = headBox && headBox.width > 1 ? headBox : sayBox;
    const marginStart = rtlDir ? Math.max(0, 1920 - edge.right) : Math.max(0, edge.left);
    const marginEnd = rtlDir ? Math.max(0, sayBox.left) : Math.max(0, 1920 - sayBox.right);
    const gap = 64;
    const availW = Math.max(240, 1920 - marginStart - marginEnd);
    const bottomMargin = Math.max(150, 1080 - sayBox.bottom);
    const availH = Math.max(200, 1080 - orig.top - bottomMargin);
    const maxPicW = Math.min(availW * .46, Math.max(240, availW - 420 - gap));
    let outerW, outerH, imgW, imgH;
    pic.style.padding = '0';
    const m = innerMetrics(pic);
    if (desired === 'cover') {
      outerW = maxPicW;
      outerH = availH;
      imgW = Math.max(1, outerW - m.padX);
      imgH = Math.max(1, outerH - m.padY);
      media.style.width = '100%';
      media.style.height = '100%';
      img.style.objectFit = 'cover';
    } else {
      const size = fitWhole(nw, nh, Math.max(1, maxPicW - m.padX),
        Math.max(1, availH - m.padY));
      imgW = size.w;
      imgH = size.h;
      outerW = imgW + m.padX;
      outerH = imgH + m.padY;
      media.style.width = imgW + 'px';
      media.style.height = imgH + 'px';
      img.style.objectFit = 'contain';
      img.classList.add('whole');
    }
    placePicture(pic, marginStart, orig.top, outerW, outerH);
    const sayStart = marginStart + outerW + gap;
    say.style.insetInlineStart = sayStart + 'px';
    say.style.insetInlineEnd = marginEnd + 'px';
    say.style.top = orig.top + 'px';
    say.style.bottom = (1080 - (orig.top + availH)) + 'px';
    say.style.height = 'auto';
    say.style.display = 'flex';
    say.style.alignItems = 'center';
    say.style.textAlign = 'start';
    return;
  }
  let availH = orig.height;
  if (say && say.textContent.trim()) {
    say.style.height = 'auto';
    const sr = photoBox(say, slide);
    const bottomEdge = Math.min(orig.bottom, sr.top - 24);
    availH = Math.max(40, bottomEdge - orig.top);
  }
  const maxW = orig.width - metrics.padX, maxH = availH - metrics.padY;
  if (maxW <= 0 || maxH <= 0) return;
  const mode = photoFitMode(img, nw, nh, maxW, maxH);
  if (mode === 'contain') {
    pic.style.padding = '0';
    const m = innerMetrics(pic);
    const size = fitWhole(nw, nh, Math.max(1, orig.width - m.padX),
      Math.max(1, availH - m.padY));
    const outerW = size.w + m.padX, outerH = size.h + m.padY;
    const left = startInset + Math.max(0, (orig.width - outerW) / 2);
    const top = orig.top + Math.max(0, (availH - outerH) / 2);
    placePicture(pic, left, top, outerW, outerH);
    media.style.width = size.w + 'px';
    media.style.height = size.h + 'px';
    img.style.objectFit = 'contain';
    img.classList.add('whole');
  } else {
    placePicture(pic, startInset, orig.top, orig.width, availH);
    media.style.width = '100%';
    media.style.height = '100%';
    img.style.objectFit = 'cover';
  }
}

function fitPhotoSlide(slide) {
  if (!slide || !slide.classList) return;
  $$('img.photo', slide).forEach(img => {
    if (!img._photoLoad) {
      img._photoLoad = true;
      img.addEventListener('load', () => {
        const own = img.closest('.slide');
        if (own) fitPhotoSlide(own);
      });
    }
    if (!img.complete || !img.naturalWidth) return;
    if (img.closest('.cal')) return;
    if (slide.classList.contains('t-picture')) {
      const pic = img.closest('.pic');
      if (pic) fitPictureSlide(img, slide);
    } else if (img.closest('.qfig')) {
      fitQuotePhoto(img);
    } else if (img.closest('.art')) {
      fitArticlePhoto(img, img.closest('.art'));
    }
  });
}
