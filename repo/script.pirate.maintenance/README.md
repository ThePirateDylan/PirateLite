# The Pirate Maintenance

Open Maintenance to see the count and size of cached installer ZIPs and thumbnails. Select either row for a targeted cleanup. Clean now also handles old temporary files. Refresh Pirate artwork is limited to the installed Pirate add-ons’ branding. Each manual action asks for confirmation and reports removals, including partial results after cancellation.

## Storage recommendations

The existing service checks when Kodi is idle after startup and every six hours during longer sessions. A notification identifies the cache and directs the user to the Maintenance menu. Each category can warn once in seven days, including across restarts. Scans are read-only and run independently of startup cleanup. Monitoring and all three thresholds are editable in the add-on settings.

The defaults are 50 package ZIPs or 200 MiB of ZIPs, and 500 MiB of thumbnails. These starting points follow the installed EZ Maintenance+ configuration. The count catches many small installers, while a separate size limit catches a few large ones. Six hours covers a long session without continually walking the thumbnail tree; a week between reminders leaves time to act.

## Cleanup policy

- Packages are regular ZIPs directly in Kodi’s installer cache, resolved through `special://home/addons/packages`. All ZIPs count towards the warning. Only ZIPs older than seven days qualify for removal.
- Temporary cleanup handles top-level `.tmp` and `.cache` files older than 24 hours in `special://temp` and `special://home/cache`. It skips logs, databases, locks, partial downloads, subdirectories and filesystem redirects.
- Thumbnails are measured under `special://thumbnails` for the active profile. Artwork removal goes through Kodi’s texture API. The report counts removed texture records separately and credits file sizes only for verified removals. Byte totals are logical file sizes. Disk allocation and free-space readings can differ.
- A busy installer, playback, TV Guide preparation, shutdown, or an unreadable installer state stops cleanup. Manual and startup runs share the same age limits and an exclusive lock. Recent or changing files are retained.
- Startup cleanup defaults to enabled. When eligible files exist, the service asks for permission before the first deletion. The user can allow recurring cleanup, skip this launch, or turn it off. Startup thumbnail clearing remains a separate opt-in. The storage monitor never grants cleanup permission.

EZ Maintenance+ was inspected as a functional reference. Pirate Maintenance uses its own implementation and has no dependency on EZ Maintenance+.
