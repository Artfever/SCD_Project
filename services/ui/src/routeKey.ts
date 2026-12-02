/** The part of the address that names a page: `/runs/abc` and `/runs/xyz` are both "runs". */
export const sectionOf = (pathname: string): string => pathname.split('/')[1] ?? '';
