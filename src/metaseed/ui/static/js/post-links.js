// Links that change something are posted, not followed (#656).
//
// The interface refuses a cross-site request only for the methods that write;
// a GET goes through from any web page. A link marked data-post therefore
// submits a form to its href instead. An onclick that prevented the default
// (a declined confirm()) stops it as it stops a plain link.
document.addEventListener('click', function(e) {
    var link = e.target.closest('a[data-post]');
    if (!link || e.defaultPrevented || e.button !== 0) {
        return;
    }
    e.preventDefault();
    var form = document.createElement('form');
    form.method = 'post';
    form.action = link.getAttribute('href');
    document.body.appendChild(form);
    form.submit();
});
