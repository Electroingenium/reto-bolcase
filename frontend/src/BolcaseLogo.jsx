import { useId } from 'react'

const treadRows = Array.from({ length: 12 }, (_, index) => index * 7 - 47)
const shoulderAngles = Array.from({ length: 8 }, (_, index) => index * 45)
const tyreBelt = 'M0 -21C12 -21 16 -18 18 -13C22 -6 22 6 18 13C16 18 12 21 0 21A10.5 21 0 0 0 0 -21Z'

export default function BolcaseLogo() {
  const id = useId()
  const ref = (name) => `url(#${id}-${name})`

  return <svg className="brand-logo" viewBox="0 0 100 100" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id={id + '-silver'} x1="20%" y1="0%" x2="77%" y2="100%">
        <stop stopColor="#747a7c" /><stop offset=".45" stopColor="#d1d4d4" /><stop offset="1" stopColor="#555a5c" />
      </linearGradient>
      <linearGradient id={id + '-gold'} x2="0" y2="100%">
        <stop stopColor="#fffbb4" /><stop offset=".43" stopColor="#fff419" /><stop offset="1" stopColor="#b9a600" />
      </linearGradient>
      <linearGradient id={id + '-rubber'} x1="0" y1="5%" x2="72%" y2="100%">
        <stop stopColor="#50534d" /><stop offset=".5" stopColor="#292d27" /><stop offset="1" stopColor="#131510" />
      </linearGradient>
      <linearGradient id={id + '-belt'} x1="0" y1="0" x2="0" y2="100%">
        <stop stopColor="#686b61" /><stop offset=".5" stopColor="#383b33" /><stop offset="1" stopColor="#1c1e19" />
      </linearGradient>
      <clipPath id={id + '-belt-clip'}><path d={tyreBelt} /></clipPath>
      <path id={id + '-top'} d="M 9,47 A 41,41 0 0 1 91,47" />
      <path id={id + '-bottom'} d="M 10,55 A 40,40 0 0 0 90,55" />
    </defs>
    <circle cx="50" cy="50" r="48.6" fill="#fafafa" stroke="#cccdcf" strokeWidth="1.1" />
    <circle cx="50" cy="50" r="36" fill={ref('silver')} stroke="#96999b" strokeWidth=".7" />
    <path d="M14 50 A36 36 0 0 1 86 50Z" fill="#fff" opacity=".17" />
    <path d="M8 50 A42 42 0 0 0 24 83 M92 50 A42 42 0 0 1 76 83" fill="none" stroke="#848aab" strokeWidth=".65" />
    <path d="M50 14.5 59 40.1 86 40.8 64.5 57.1 72.1 82.4 50 67 27.9 82.4 35.5 57.1 14 40.8 41 40.1Z" fill={ref('gold')} />
    <path d="M50 14.5 50 51 86 40.8 64.5 57.1 72.1 82.4 50 51 27.9 82.4 35.5 57.1 50 51 14 40.8 41 40.1Z" fill="#756900" opacity=".14" />
    <g transform="translate(46 51) rotate(4)">
      <path d={tyreBelt} fill={ref('belt')} stroke="#242720" strokeWidth=".8" />
      <g clipPath={ref('belt-clip')}>
        <g className="brand-wheel-tread">
          {treadRows.map((row, index) => <g key={row} transform={`translate(0 ${row})`}>
            <path d="M2 0 10 2.8 13 1.8 22 3.3V6L14 4.7 11 5.5 2 2.8Z" fill="#171914" />
            <path d="M3 2.7 11 5.2 14 4.4 22 5.8" fill="none"
              stroke={index % 2 === 0 ? '#969a87' : '#6a6f60'} strokeWidth="1.25" />
          </g>)}
        </g>
      </g>
      <g transform="scale(.5 1)">
        <path d="M0 -21A21 21 0 1 1 0 21A21 21 0 1 1 0 -21Z M0 -7A5.5 7 0 1 0 0 7A5.5 7 0 1 0 0 -7Z"
          fill={ref('rubber')} fillRule="evenodd" stroke="#171a14" strokeWidth=".7" />
        <ellipse rx="9" ry="10" fill="none" stroke="#181a15" strokeWidth="1.15" />
        <g className="brand-wheel-face">
          {shoulderAngles.map((angle, index) => <path key={angle} transform={`rotate(${angle})`}
            d="M-2.2-15.5 0-17.5 2.2-15.5" fill="none" stroke={index === 0 ? '#a3a595' : '#65695c'}
            strokeWidth="1.8" strokeLinecap="round" />)}
        </g>
      </g>
    </g>
    <g className="brand-logo-lettering">
      <text><textPath href={'#' + id + '-top'} startOffset="50%" textAnchor="middle">RECAUCHUTADOS</textPath></text>
      <text><textPath href={'#' + id + '-bottom'} startOffset="50%" textAnchor="middle">BOLCASE</textPath></text>
    </g>
  </svg>
}
