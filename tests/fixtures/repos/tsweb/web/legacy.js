const { formatPrice } = require("../src/lib/format");

function show() {
  return formatPrice(1);
}

module.exports = { show };
