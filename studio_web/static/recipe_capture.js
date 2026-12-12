async function saveStudioRecipe(image, button) {
  if (!image?.filename) return showToast('请先打开一张本机画廊原图');
  if (button.disabled) return;
  button.disabled = true;
  try {
    const response = await fetch('/api/creator/add', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({filename: image.filename, subfolder: image.subfolder || '',
        title: image.filename.replace(/\.png$/i, '')})
    });
    const row = await response.json();
    if (row.error) throw Error(row.error);
    showToast('配方已保存到创作库，可在库内修改名称和分组');
    const link = document.createElement('a');
    link.href = '/creator.html#recipe/' + row.id;
    link.textContent = '查看配方 ↗';
    link.className = button.className;
    button.parentElement.querySelector('[data-recipe-link]')?.remove();
    link.dataset.recipeLink = '1';
    button.after(link);
  } catch (e) { showToast(e.message); }
  finally { button.disabled = false; }
}
