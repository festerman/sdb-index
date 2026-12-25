#!/bin/sh

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo "Usage: $0 <bildid-leader> <start> [end]" >&2
  exit 1
fi

leader=$1
case "$leader" in
  ''|*[!A-Za-z0-9_-]*)
    echo "Invalid bildid leader: $leader" >&2
    exit 1
    ;;
esac

case "$2" in
  ''|*[!0-9]*) echo "Start must be a positive image number" >&2; exit 1 ;;
esac
case "${3-$2}" in
  ''|*[!0-9]*) echo "End must be a positive image number" >&2; exit 1 ;;
esac

start=$(printf '%s' "$2" | sed 's/^0*//')
end=$(printf '%s' "${3-$2}" | sed 's/^0*//')
start=${start:-0}
end=${end:-0}
if ! [ "$start" -ge 1 ] 2>/dev/null || ! [ "$end" -ge "$start" ] 2>/dev/null; then
  echo "Image numbers must be positive, and end must not precede start" >&2
  exit 1
fi

mkdir -p images || exit 1
n=$start
while [ "$n" -le "$end" ]; do
  id=$(printf '%s_%05d' "$leader" "$n")
  file="images/$id.jpg"
  if [ -e "$file" ] || [ -L "$file" ]; then
    echo "Skipping existing $file"
  else
    echo "Downloading $file"
    curl --fail --location --remove-on-error \
      --referer 'https://sok.riksarkivet.se/' \
      --output "$file" \
      "https://lbiiif.riksarkivet.se/arkis!$id/full/max/0/default.jpg" || exit 1
  fi
  [ "$n" -eq "$end" ] && break
  n=$((n + 1))
done
