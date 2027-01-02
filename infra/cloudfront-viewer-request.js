// CloudFront JS 2.0, viewer request on the NYCConsult website only.
function handler(event) {
  var r = event.request;
  var host = r.headers.host.value.toLowerCase();
  if (host !== 'nycconsult.com' && host !== 'www.nycconsult.com') return r;
  if (r.method !== 'GET' && r.method !== 'HEAD') return r;
  var path = r.uri;
  if (path === '/index.html') path = '/';
  if (/^\/(services|insights|experience|engagement|approach|industries)\/?$/.test(path)) {
    path = path.replace(/\/?$/, '/index.html');
  }
  if (host === 'nycconsult.com' && path === r.uri) return r;
  var parts = [];
  Object.keys(r.querystring).forEach(function(key) {
    var item = r.querystring[key];
    (item.multiValue || [item]).forEach(function(v) {
      parts.push(key + '=' + v.value);
    });
  });
  var url = 'https://nycconsult.com' + path + (parts.length ? '?' + parts.join('&') : '');
  return {statusCode:301, statusDescription:'Moved Permanently', headers:{location:{value:url}}};
}
