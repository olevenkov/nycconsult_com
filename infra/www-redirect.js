// CloudFront Function (viewer request): send www.nycconsult.com to nycconsult.com.
function handler(event) {
  var request = event.request;
  if (request.headers.host.value !== 'www.nycconsult.com') return request;
  var query = Object.keys(request.querystring).map(function (key) {
    var value = request.querystring[key].value;
    return value ? key + '=' + value : key;
  }).join('&');
  return {
    statusCode: 301,
    statusDescription: 'Moved Permanently',
    headers: { location: { value: 'https://nycconsult.com' + request.uri + (query ? '?' + query : '') } }
  };
}
