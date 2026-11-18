import { classifyError } from '../lib/format.js';

/** Loading / error / unavailable wrapper around an async card body. */
export default function StatePanel({ status, error, retry, skeletonHeight = 160, unavailableText, notFoundText, children }) {
  if (status === 'loading') {
    return <div className="skeleton" style={{ height: skeletonHeight }} aria-busy="true" aria-label="Loading" />;
  }
  if (status === 'error') {
    const kind = classifyError(error);
    if (kind === 'unavailable') {
      return (
        <div className="notice" role="status">
          <div className="msg">
            <strong>Not available yet for this session</strong>
            <span>{unavailableText || 'This part of the pipeline has not been implemented for real recordings.'}</span>
          </div>
        </div>
      );
    }
    if (kind === 'not_found' && notFoundText) {
      return (
        <div className="notice" role="status">
          <div className="msg">
            <strong>Not available for this session</strong>
            <span>{notFoundText}</span>
          </div>
        </div>
      );
    }
    if (kind === 'not_found') {
      return (
        <div className="notice error" role="alert">
          <div className="msg">
            <strong>Session not found</strong>
            <span>The backend has no record with this id. It may have been removed or renamed.</span>
          </div>
        </div>
      );
    }
    if (kind === 'offline') {
      return (
        <div className="notice error" role="alert">
          <div className="msg">
            <strong>Backend unreachable</strong>
            <span>{error.message}</span>
          </div>
          {retry && (
            <button type="button" className="btn small" onClick={retry}>
              Retry
            </button>
          )}
        </div>
      );
    }
    return (
      <div className="notice error" role="alert">
        <div className="msg">
          <strong>Something went wrong</strong>
          <span>{error && error.message}</span>
        </div>
        {retry && (
          <button type="button" className="btn small" onClick={retry}>
            Retry
          </button>
        )}
      </div>
    );
  }
  return children;
}
