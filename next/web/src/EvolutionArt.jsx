const ink = '#172c4d', cobalt = '#3159c9', blue = '#86abea', ice = '#eaf0fa'
const sky = '#cbe7ff', orange = '#ff883e', peach = '#ffc997'

function Star({ x, y, size = 1 }) {
  return <path transform={`translate(${x} ${y}) scale(${size})`} fill="white" stroke={blue}
    d="M0-8Q1-1 7 0Q1 1 0 8Q-1 1-7 0Q-1-1 0-8Z" />
}

function Photo({ x, y, scale = 1, color = sky }) {
  return <g transform={`translate(${x} ${y}) scale(${scale})`}>
    <rect width="40" height="30" rx="4" fill={color} />
    <circle cx="29" cy="8" r="4" fill={orange} strokeWidth="1.2" />
    <path d="M1 23L12 9l13 15 7-7 7 7v3q0 2-3 2H4q-3 0-3-2Z" fill="white" strokeWidth="1.3" />
    <path d="M3 26l9-12 10 12" fill={blue} stroke="none" />
  </g>
}

function Note({ x, y, angle = 0, color = 'white' }) {
  return <g transform={`translate(${x} ${y}) rotate(${angle} 27 34)`}>
    <path d="M6 0H39L54 15V62Q54 68 48 68H6Q0 68 0 62V6Q0 0 6 0Z" fill={color} />
    <path d="M39 0V11Q39 15 43 15H54" fill={blue} />
    <path d="M10 15h16" stroke={cobalt} strokeWidth="4" />
    <path d="M10 26h33M10 34h19M10 51h32M10 59h23" strokeWidth="1.5" />
    <path d="M10 42h33" stroke={peach} strokeWidth="6" />
    <path d="M10 42h33" />
  </g>
}

function Capture() {
  return <>
    <g transform="rotate(-6 57 56)">
      <rect x="30" y="9" width="57" height="93" rx="10" fill={blue} />
      <rect x="27" y="7" width="57" height="93" rx="10" fill="white" />
      <path d="M50 13h12M47 94h17" strokeWidth="3" />
      <Photo x={36} y={20} />
      <path d="M37 59h36M37 67h23M37 75h37M37 83h27" />
      <rect x="22" y="61" width="68" height="12" rx="3" fill={peach} fillOpacity=".5" stroke={orange} />
      <path d="M18 67H94" stroke={orange} />
    </g>
    <path d="M96 52q8-9 19-5l-5-7m5 7-8 4" stroke={cobalt} strokeWidth="3" />
    <Note x={122} y={24} angle={5} />
    <Star x={109} y={16} />
    <Star x={182} y={80} size={.7} />
  </>
}

function Index() {
  return <>
    <Note x={19} y={12} angle={-6} color={blue} />
    <Note x={26} y={19} color={ice} />
    <Note x={34} y={26} angle={4} />
    <path d="M95 44h19m-7-7 7 7-7 7" stroke={cobalt} strokeWidth="3" />
    <path d="M119 33q0-11 31-11t31 11v51q0 11-31 11t-31-11Z" fill={sky} />
    <path d="M173 37v52l7-5V35" fill={cobalt} stroke="none" />
    <path d="M128 41v47" stroke="white" strokeWidth="5" />
    <ellipse cx="150" cy="33" rx="31" ry="11" fill="white" />
    <ellipse cx="150" cy="33" rx="22" ry="6" fill={ice} stroke="none" />
    <path d="M119 49c0 15 62 15 62 0M119 67c0 15 62 15 62 0" />
    <path d="M166 52h4m-4 18h4m-4 17h4" stroke={cobalt} strokeWidth="3" />
    <rect x="74" y="60" width="77" height="24" rx="5" fill="white" />
    {[cobalt, sky, orange, peach, blue].map((color, i) =>
      <rect key={i} x={80 + i * 14} y="66" width="10" height="12" rx="2" fill={color} strokeWidth="1.3" />)}
    <Star x={104} y={16} />
  </>
}

function Search() {
  return <>
    {[sky, peach, blue].map((color, i) =>
      <g key={color} transform={`translate(${i === 1 ? 33 : 23} ${11 + i * 31})`}>
        <rect width="101" height="26" rx="5" fill={i === 1 ? '#fff2e6' : 'white'} />
        <Photo x={5} y={4} scale={.6} color={color} />
        <path d="M36 9h53M36 17h36" />
      </g>)}
    <path d="M145 70l14 11" strokeWidth="7" />
    <path d="M151 80l8-10 22 18q4 4 0 9t-9 1Z" fill={cobalt} />
    <path d="M161 77l17 14" stroke="white" />
    <circle cx="127" cy="54" r="30" fill={cobalt} />
    <circle cx="127" cy="54" r="25" fill="#effaff" />
    <path d="M110 49q1-7 10-11" stroke="white" strokeWidth="5" />
    <path d="M111 54h32" stroke={peach} strokeWidth="12" />
    <path d="M111 54h32M115 66h21" strokeWidth="2.5" />
    <Star x={165} y={20} />
  </>
}

function Graph() {
  return <>
    <path d="M43 24L99 53 149 23M99 53l-38 34M99 53l59 29" stroke={cobalt} strokeWidth="2.6" />
    <path d="M43 24L25 66l36 21M149 23l32 24-23 35M61 87l54 11 43-16" stroke={cobalt} strokeDasharray="3 5" />
    <circle cx="25" cy="66" r="6" fill={peach} />
    <circle cx="181" cy="47" r="5" fill={orange} />
    <circle cx="115" cy="98" r="5" fill={blue} />
    <Photo x={26} y={11} scale={.85} />
    <Photo x={44} y={74} scale={.85} color={peach} />
    <Photo x={132} y={10} scale={.85} color={blue} />
    <Photo x={141} y={69} scale={.85} color={blue} />
    <circle cx="99" cy="53" r="30" fill={ice} stroke={cobalt} />
    <Photo x={79} y={38} />
    <Star x={80} y={15} size={.8} />
  </>
}

function Answer() {
  return <>
    <Note x={26} y={29} angle={-7} color={ice} />
    <path d="M76 18h82q11 0 11 11v37q0 11-11 11h-43l-22 16 3-16H76q-11 0-11-11V29q0-11 11-11Z" fill={blue} />
    <path d="M73 14h82q11 0 11 11v37q0 11-11 11h-43L90 89l3-16H73q-11 0-11-11V25q0-11 11-11Z" fill="white" />
    <path d="M78 30h71M78 41h44" strokeWidth="2.5" />
    <path d="M83 52h-4v10h4m10-10h4v10h-4m-6-5h2" stroke={cobalt} />
    <path d="M106 57h25" stroke={peach} strokeWidth="7" />
    <path d="M106 57h25" strokeWidth="1.5" />
    <circle cx="154" cy="76" r="21" fill="#30b986" />
    <path d="M143 75l8 8 14-16" stroke="white" strokeWidth="5" />
    <Star x={39} y={14} />
  </>
}

function Feedback() {
  return <>
    <path d="M60 28q45-39 88-3l-2-12m2 12-13 1M143 89q-27 18-53 11l8-6m-8 6 6 8" stroke={cobalt} strokeWidth="3" />
    <path d="M24 84V36q0-6 6-6h25l8 9h43q6 0 6 6v39Z" fill={orange} />
    <Photo x={48} y={35} scale={1.3} color={blue} />
    <path d="M24 85l-6-27q-1-6 6-6h75q5 0 6 6l7 28q1 5-6 5H32q-7 0-8-6Z" fill={peach} />
    <path d="M33 61h32" stroke="white" strokeWidth="5" />
    <path d="M131 75V53q14-10 15-23c10-3 11 8 7 19h17q7 0 6 7l-5 18q-1 6-8 6h-18Z" fill={sky} />
    <path d="M156 54h12" stroke="white" strokeWidth="3" />
    <rect x="117" y="50" width="15" height="32" rx="3" fill={cobalt} />
    <circle cx="124" cy="75" r="2" stroke="none" fill="white" />
    <Star x={181} y={31} size={.8} />
  </>
}

function Robot() {
  return <>
    <path d="M95 26l-4-15" strokeWidth="3" />
    <circle cx="90" cy="9" r="5" fill={orange} />
    <path d="M105 83q26 9 39-20l-10-7q-9 20-25 15Z" fill={ice} />
    <path d="M123 66l7 10m-1-15 10 8" />
    <path d="M134 58q-6-14 1-12l3 4 10-15c4-5 9-1 6 4l-7 10q9 1 6 8l-8 8Z" fill="white" />
    <path d="M145 54l6 3" />
    <path d="M70 71Q41 89 57 102l10-4 12-17" fill={ice} />
    <path d="M53 90l14 3" />
    <path d="M69 71q-10 11-4 26c4 11 38 13 47 3q8-14-3-31Z" fill="white" />
    <path d="M70 94q14 11 39 2" stroke={ice} strokeWidth="6" />
    <rect x="83" y="84" width="15" height="7" rx="3.5" fill={orange} />
    <g transform="rotate(-8 91 48)">
      <rect x="46" y="38" width="90" height="22" rx="10" fill={cobalt} />
      <rect x="54" y="18" width="74" height="58" rx="27" fill="white" />
      <path d="M61 56q6 18 36 16" stroke={ice} strokeWidth="5" />
      <rect x="66" y="28" width="55" height="36" rx="17" fill={ink} />
      <path d="M76 45q4-11 9 0m17 0q5-11 9 0M88 51q6 7 12 0" stroke="#80d9ff" strokeWidth="3" />
    </g>
    <Star x={39} y={27} />
    <Star x={154} y={14} size={.8} />
  </>
}

const scenes = { capture: Capture, index: Index, search: Search, graph: Graph, answer: Answer, feedback: Feedback, robot: Robot }

export default function EvolutionArt({ kind, ...props }) {
  const Scene = scenes[kind]
  return <svg viewBox="0 0 200 112" aria-hidden="true" fill="none" stroke={ink}
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...props}>
    <ellipse cx="100" cy="103" rx={kind === 'robot' ? 47 : 67} ry="4" fill={ice} stroke="none" />
    <Scene />
  </svg>
}
