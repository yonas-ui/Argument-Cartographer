import { memo } from 'react'
import { Handle, Position } from '@xyflow/react'
import { STATUS_LABEL } from '../graph.js'

function ClaimNode({ data, selected }) {
  const { claim, color, dim } = data
  return (
    <div className={`claim ${claim.status} ${claim.kind} ${selected ? 'selected' : ''} ${dim ? 'dim' : ''}`}
      style={{ '--lane': color }}>
      <Handle type="target" position={Position.Bottom} isConnectable={false} />
      <div className="claim-head">
        <span className="who">{claim.speaker}</span>
        <span className={`chip ${claim.status}`}>{STATUS_LABEL[claim.status]}</span>
      </div>
      <p>{claim.text}</p>
      <Handle type="source" position={Position.Top} isConnectable={false} />
    </div>
  )
}

export default memo(ClaimNode)

export const LaneNode = memo(function LaneNode({ data }) {
  return <div className="lane" style={{ '--lane': data.color }}>{data.label}</div>
})
